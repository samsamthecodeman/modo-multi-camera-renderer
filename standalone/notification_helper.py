"""Deliver a legacy native notification using the modern SMTP implementation."""
import json
from pathlib import Path
import smcr_email


def deliver(job_path):
    path = Path(job_path)
    job = json.loads(path.read_text(encoding='utf-8'))
    result = {'state': 'failed'}
    password = ''
    try:
        current = smcr_email.load_settings()
        settings = smcr_email.settings_with_defaults(job['settings'])
        if not current['enabled']:
            result = {'state': 'disabled'}
            return
        identity = ('host', 'port', 'security', 'username')
        if any(current.get(key) != settings.get(key) for key in identity):
            raise ValueError('SMTP account settings changed during rendering. Check Email Settings.')
        password = smcr_email.password_from_settings(current)
        smcr_email.send_email(settings, password, job['context'], job['status'])
        result = {'state': 'sent', 'recipient': settings['recipient']}
    except Exception as error:
        result['error'] = smcr_email.safe_error(error, password)
    finally:
        smcr_email._write_json(Path(job['result_path']), result)
        path.unlink(missing_ok=True)
