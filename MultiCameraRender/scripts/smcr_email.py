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
import string
import ssl
import threading
import uuid


DEFAULTS = {'enabled': False, 'on_complete': True, 'on_error': True,
            'host': '', 'port': 587, 'security': 'STARTTLS', 'username': '',
            'sender': '', 'recipient': '', 'remember_password': False}


TEMPLATE_DEFAULTS = {
    'complete_subject': 'Render complete: {scene_name}',
    'complete_body': ('Multi-Camera Render: completed successfully\n\nScene: {scene}\n'
                      'Frames: {first} to {last}, step {step}\nCameras: {cameras}\n'
                      'Completed camera frames: {completed} / {total}\nElapsed: {elapsed}\n'
                      'Output: {output}\n\nSent by Multi-Camera Render. No images or log files are attached.\n'),
    'error_subject': 'Render failed: {scene_name}',
    'error_body': ('Multi-Camera Render: render error\n\nScene: {scene}\n'
                   'Frames: {first} to {last}, step {step}\nCameras: {cameras}\n'
                   'Completed camera frames: {completed} / {total}\nElapsed: {elapsed}\n'
                   'Output: {output}\n\nError:\n{error}\n\n'
                   'Sent by Multi-Camera Render. No images or log files are attached.\n'),
    'test_subject': 'Multi-Camera Render: test email',
    'test_body': 'Email notifications are configured successfully.\n',
}
DEFAULTS.update(TEMPLATE_DEFAULTS)
PLACEHOLDERS = ('scene', 'scene_name', 'first', 'last', 'step', 'cameras',
                'completed', 'total', 'elapsed', 'output', 'error', 'status')


def validate_templates(settings):
    for key, default in TEMPLATE_DEFAULTS.items():
        value = settings.get(key, default)
        if not isinstance(value, str):
            raise ValueError(key.replace('_', ' ').title() + ' must be text.')
        if key.endswith('_subject') and any(c in value for c in '\r\n\x00'):
            raise ValueError('Email subjects must be a single line.')
        try:
            for literal, field, spec, conversion in string.Formatter().parse(value):
                if field is not None and (field not in PLACEHOLDERS or spec or conversion):
                    raise ValueError('Unknown or unsupported placeholder {' + field + '}.')
        except ValueError as error:
            raise ValueError(key.replace('_', ' ').title() + ': ' + str(error) +
                             ' Use named placeholders such as {scene_name}; use {{ and }} for literal braces.') from None


def template_values(context=None, status=None):
    context = context or {}
    result = status or {}
    scene = str(context.get('scene', 'Unknown scene'))
    return {'scene': scene, 'scene_name': Path(scene).name,
            'first': str(context.get('first', '?')), 'last': str(context.get('last', '?')),
            'step': str(context.get('step', '?')),
            'cameras': ', '.join(str(c.get('name', c.get('id', '?'))) for c in context.get('cameras', [])),
            'completed': str(result.get('completed', '?')), 'total': str(result.get('total', '?')),
            'elapsed': str(context.get('elapsed', 'Unknown')),
            'output': str(result.get('batch_dir') or context.get('output', 'Unknown')),
            'error': str(result.get('error', ''))[:4000],
            'status': str(result.get('state', 'test'))}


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


def validate_connection_settings(settings):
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
    if result['port'] == 465 and result['security'] != 'SSL/TLS':
        raise ValueError('Port 465 requires SSL/TLS. Use port 587 for STARTTLS.')
    if result['port'] == 587 and result['security'] != 'STARTTLS':
        raise ValueError('Port 587 requires STARTTLS. Use port 465 for SSL/TLS.')
    return result


def validate_settings(settings, password=None):
    result = validate_connection_settings(settings)
    validate_templates(result)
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
    validate_templates(result)
    result.pop('password_encrypted', None)
    if result['remember_password'] and password:
        result['password_encrypted'] = base64.b64encode(_windows_protect(password.encode('utf-8'))).decode('ascii')
    return result


def notification_needed(settings, status, mode='render'):
    return (mode == 'render' and bool(status.get('exited', True)) and settings.get('enabled', False)
            and ((status.get('state') == 'complete' and settings.get('on_complete', True))
                 or (status.get('state') == 'failed' and settings.get('on_error', True))))


def make_message(settings, context, status=None):
    settings = settings_with_defaults(settings)
    validate_templates(settings)
    event = 'test' if status is None else ('complete' if status.get('state') == 'complete' else 'error')
    values = template_values(context, status)
    # Newlines in scene/item names cannot create extra email headers.
    subject_values = {key: value.replace('\r', ' ').replace('\n', ' ') for key, value in values.items()}
    message = EmailMessage()
    message['From'] = settings['sender']
    message['To'] = settings['recipient']
    message['Date'] = format_datetime(datetime.now(timezone.utc))
    message['Subject'] = settings[event + '_subject'].format_map(subject_values)
    message.set_content(settings[event + '_body'].format_map(values))
    return message


class SMTPDiagnosticError(RuntimeError):
    def __init__(self, phase, settings, error, password):
        self.phase = phase
        target = '{0}:{1} ({2})'.format(settings['host'], settings['port'], settings['security'])
        if isinstance(error, smtplib.SMTPAuthenticationError):
            detail = 'Login rejected (SMTP {0}). Check the SMTP username and app password.'.format(error.smtp_code)
        elif isinstance(error, smtplib.SMTPServerDisconnected):
            detail = 'The server closed the connection unexpectedly.'
        elif isinstance(error, ssl.SSLError):
            detail = 'TLS negotiation failed: ' + str(error)
        elif isinstance(error, (TimeoutError, ConnectionError)):
            detail = 'The connection timed out or was interrupted: ' + str(error)
        else:
            detail = str(error)
        if phase == 'Signing in' and settings['host'].lower() in ('smtp.gmail.com', 'smtp.googlemail.com'):
            detail += ' Gmail requires a Google account address and a Google app password, with 2-Step Verification enabled.'
        elif isinstance(error, smtplib.SMTPServerDisconnected):
            detail += ' Check that the port matches the TLS mode, or try the other supported port.'
        super().__init__(safe_error(phase + ' failed at ' + target + ': ' + detail, password))


def _login_once(server, username, password):
    # smtplib.login retries the same credentials using other advertised methods.
    # A later disconnect can hide the first useful authentication rejection.
    features = server.esmtp_features
    original = features.get('auth', '') if isinstance(features, dict) else ''
    advertised = original.upper().split()
    chosen = next((m for m in ('CRAM-MD5', 'PLAIN', 'LOGIN') if m in advertised), None)
    if chosen:
        features['auth'] = chosen
    try:
        server.login(username, password)
    finally:
        if chosen:
            features['auth'] = original


def _smtp_operation(settings, password='', message=None):
    phase = 'Connecting / waiting for SMTP greeting'
    server = None
    try:
        tls = ssl.create_default_context()
        if settings['security'] == 'SSL/TLS':
            server = smtplib.SMTP_SSL(settings['host'], settings['port'], timeout=15, context=tls)
        else:
            server = smtplib.SMTP(settings['host'], settings['port'], timeout=15)
        phase = 'SMTP greeting'
        code, response = server.ehlo()
        if code != 250:
            raise smtplib.SMTPHeloError(code, response)
        if settings['security'] == 'STARTTLS':
            phase = 'STARTTLS negotiation'
            server.starttls(context=tls)
            phase = 'SMTP greeting after STARTTLS'
            code, response = server.ehlo()
            if code != 250:
                raise smtplib.SMTPHeloError(code, response)
        if message is None:
            return {'host': settings['host'], 'port': settings['port'],
                    'security': settings['security'], 'tls_verified': True,
                    'login_attempted': False, 'email_sent': False}
        if settings['username']:
            phase = 'Signing in'
            _login_once(server, settings['username'], password)
        phase = 'Sending message'
        refused = server.send_message(message, from_addr=settings['sender'], to_addrs=[settings['recipient']])
        if refused:
            raise RuntimeError('The mail server refused the recipient.')
        # The server accepted DATA already. A QUIT/cleanup failure must not turn
        # an accepted message into a false failure or encourage duplicate sends.
        try:
            server.quit()
        except Exception:
            pass
    except Exception as error:
        raise SMTPDiagnosticError(phase, settings, error, password) from None
    finally:
        if server is not None:
            try:
                server.close()
            except Exception:
                pass


def check_connection(settings):
    """Check SMTP greeting and TLS only. Never authenticates or sends a message."""
    return _smtp_operation(validate_connection_settings(settings))


def send_email(settings, password, context=None, status=None):
    settings = validate_settings(settings, password)
    _smtp_operation(settings, password, make_message(settings, context or {}, status))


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
    def __init__(self, settings, password, context=None, status=None, connection_only=False):
        # Validate before starting a thread; errors never need to expose credentials.
        self.settings = (validate_connection_settings(settings) if connection_only
                         else validate_settings(dict(settings), password))
        self.path = data_directory() / 'notifications' / (uuid.uuid4().hex + '.json')
        initial = {'state': 'sending', 'kind': 'connection' if connection_only else ('test' if status is None else 'render'),
                   'host': self.settings['host'], 'port': self.settings['port'], 'security': self.settings['security'],
                   'recipient': self.settings['recipient'],
                   'started': datetime.now(timezone.utc).isoformat()}
        _write_json(self.path, initial)

        def deliver():
            result = dict(initial)
            try:
                if connection_only:
                    result.update(check_connection(self.settings), state='connected')
                else:
                    send_email(self.settings, password, context, status)
                    result['state'] = 'sent'
                result['finished'] = datetime.now(timezone.utc).isoformat()
            except Exception as error:
                result.update(state='failed', error=safe_error(error, password), phase=getattr(error, 'phase', None),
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
