import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'MultiCameraRender/scripts'))
sys.path.insert(0, str(ROOT / 'standalone'))
import smcr_email

SETTINGS = dict(smcr_email.DEFAULTS, enabled=True, host='smtp.example.invalid',
                username='render-user', sender='renders@example.com', recipient='artist@example.com')
CONTEXT = {'scene': 'scene.lxo', 'first': 1, 'last': 3, 'step': 2,
           'cameras': [{'id': '1', 'name': 'Hero'}, {'id': '2', 'name': 'Detail'}], 'output': 'renders'}


class EmailTests(unittest.TestCase):
    def test_event_routing(self):
        self.assertTrue(smcr_email.notification_needed(SETTINGS, {'state': 'complete', 'exited': True}))
        self.assertTrue(smcr_email.notification_needed(SETTINGS, {'state': 'failed', 'exited': True}))
        for state in ('running', 'cancelled', 'stopped'):
            self.assertFalse(smcr_email.notification_needed(SETTINGS, {'state': state}))
        self.assertFalse(smcr_email.notification_needed(SETTINGS, {'state': 'complete', 'exited': False}))
        self.assertFalse(smcr_email.notification_needed(SETTINGS, {'state': 'complete'}, mode='inspect'))
        self.assertFalse(smcr_email.notification_needed(dict(SETTINGS, enabled=False), {'state': 'failed'}))
        self.assertFalse(smcr_email.notification_needed(dict(SETTINGS, on_error=False), {'state': 'failed'}))

    def test_validation_rejects_bad_addresses_ports_and_headers(self):
        for changes in ({'recipient': 'artist@example.com\nBcc: other@example.com'},
                        {'sender': 'invalid'}, {'recipient': 'a@example.com,b@example.com'},
                        {'host': 'https://smtp.example.com'}, {'port': 0}, {'port': 'bad'},
                        {'security': 'Plaintext'}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                smcr_email.validate_settings(dict(SETTINGS, **changes), 'test-password')
        with self.assertRaises(ValueError):
            smcr_email.validate_settings(SETTINGS, '')

    def test_message_context_and_error_without_attachments(self):
        for state in ('complete', 'failed'):
            message = smcr_email.make_message(SETTINGS, CONTEXT,
                {'state': state, 'completed': 2, 'total': 4, 'error': 'Disk full'})
            self.assertIn('scene.lxo', str(message['Subject']))
            body = message.get_content()
            self.assertIn('Hero, Detail', body)
            self.assertIn('1 to 3, step 2', body)
            self.assertIn('Disk full', body) if state == 'failed' else self.assertNotIn('Disk full', body)
            self.assertEqual(list(message.iter_attachments()), [])

    def test_starttls_before_authentication_and_one_send(self):
        server = Mock()
        server.__enter__ = Mock(return_value=server)
        server.__exit__ = Mock(return_value=False)
        server.send_message.return_value = {}
        server.ehlo.return_value = (250, b'OK')
        with patch('smcr_email.smtplib.SMTP', return_value=server) as smtp:
            smcr_email.send_email(SETTINGS, 'test-password', CONTEXT, {'state': 'complete'})
        smtp.assert_called_once_with('smtp.example.invalid', 587, timeout=15)
        methods = [call[0] for call in server.method_calls]
        self.assertLess(methods.index('starttls'), methods.index('login'))
        server.send_message.assert_called_once()
        self.assertEqual(server.send_message.call_args.kwargs['to_addrs'], ['artist@example.com'])

    def test_ssl_uses_implicit_tls(self):
        server = Mock()
        server.__enter__ = Mock(return_value=server)
        server.__exit__ = Mock(return_value=False)
        server.send_message.return_value = {}
        server.ehlo.return_value = (250, b'OK')
        with patch('smcr_email.smtplib.SMTP_SSL', return_value=server) as smtp:
            smcr_email.send_email(dict(SETTINGS, security='SSL/TLS', port=465), 'test-password')
        self.assertEqual(smtp.call_args.args, ('smtp.example.invalid', 465))
        server.starttls.assert_not_called()

    def test_connection_check_never_authenticates_or_sends(self):
        server = Mock()
        server.ehlo.return_value = (250, b'OK')
        with patch('smcr_email.smtplib.SMTP', return_value=server):
            result = smcr_email.check_connection({'host': 'smtp.example.invalid', 'port': 587, 'security': 'STARTTLS'})
        self.assertTrue(result['tls_verified'])
        self.assertFalse(result['login_attempted'])
        self.assertFalse(result['email_sent'])
        server.login.assert_not_called()
        server.send_message.assert_not_called()
        server.close.assert_called_once()

    def test_wrong_port_and_security_are_rejected_before_connecting(self):
        with patch('smcr_email.smtplib.SMTP') as connect:
            with self.assertRaisesRegex(ValueError, '465 requires SSL/TLS'):
                smcr_email.check_connection(dict(SETTINGS, port=465))
            with self.assertRaisesRegex(ValueError, '587 requires STARTTLS'):
                smcr_email.check_connection(dict(SETTINGS, security='SSL/TLS'))
        connect.assert_not_called()

    def test_authentication_rejection_is_not_hidden_by_a_retry_disconnect(self):
        server = smcr_email.smtplib.SMTP(local_hostname='renderer.local')
        server.ehlo_resp = b'OK'
        server.esmtp_features = {'auth': 'PLAIN LOGIN'}
        server.auth = Mock(side_effect=[smcr_email.smtplib.SMTPAuthenticationError(535, b'Login rejected'),
                                       smcr_email.smtplib.SMTPServerDisconnected('Disconnected')])
        with self.assertRaises(smcr_email.smtplib.SMTPAuthenticationError):
            smcr_email._login_once(server, 'test-user', 'test-password')
        server.auth.assert_called_once()
        self.assertEqual(server.esmtp_features['auth'], 'PLAIN LOGIN')

    def test_authentication_disconnect_names_the_stage_and_redacts_secret(self):
        server = Mock()
        server.ehlo.return_value = (250, b'OK')
        server.login.side_effect = smcr_email.smtplib.SMTPServerDisconnected('test-password')
        with patch('smcr_email.smtplib.SMTP', return_value=server):
            with self.assertRaises(smcr_email.SMTPDiagnosticError) as caught:
                smcr_email.send_email(dict(SETTINGS, host='smtp.gmail.com'), 'test-password')
        self.assertEqual(caught.exception.phase, 'Signing in')
        self.assertIn('Google app password', str(caught.exception))
        self.assertNotIn('test-password', str(caught.exception))

    def test_greeting_rejection_prevents_authentication(self):
        server = Mock()
        server.ehlo.return_value = (550, b'Bad greeting')
        with patch('smcr_email.smtplib.SMTP', return_value=server):
            with self.assertRaises(smcr_email.SMTPDiagnosticError) as caught:
                smcr_email.send_email(SETTINGS, 'test-password')
        self.assertEqual(caught.exception.phase, 'SMTP greeting')
        server.login.assert_not_called()
        server.send_message.assert_not_called()

    def test_quit_failure_does_not_report_accepted_email_as_failed(self):
        server = Mock()
        server.ehlo.return_value = (250, b'OK')
        server.send_message.return_value = {}
        server.quit.side_effect = smcr_email.smtplib.SMTPServerDisconnected('Closed after DATA')
        with patch('smcr_email.smtplib.SMTP', return_value=server):
            smcr_email.send_email(SETTINGS, 'test-password')
        server.send_message.assert_called_once()

    def test_delivery_failure_is_reported_without_raising_or_password(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'LOCALAPPDATA': folder}):
            with patch('smcr_email.send_email', side_effect=RuntimeError('Failed test-password')):
                task = smcr_email.EmailTask(SETTINGS, 'test-password', CONTEXT, {'state': 'failed'})
                task.thread.join(timeout=5)
            self.assertEqual(task.poll()['state'], 'failed')
            self.assertNotIn('test-password', task.path.read_text())
            self.assertIn('[redacted]', task.poll()['error'])

    def test_session_password_is_not_saved(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'LOCALAPPDATA': folder}):
            smcr_email.save_settings(SETTINGS, 'test-password')
            payload = (Path(folder) / 'MultiCameraRender/email.json').read_text()
            self.assertNotIn('test-password', payload)
            self.assertNotIn('password_encrypted', payload)

    @unittest.skipUnless(os.name == 'nt', 'Windows DPAPI storage')
    def test_windows_encrypted_password_round_trip(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'LOCALAPPDATA': folder}):
            smcr_email.save_settings(dict(SETTINGS, remember_password=True), 'test-password')
            saved = smcr_email.load_settings()
            self.assertNotIn('test-password', json.dumps(saved))
            self.assertEqual(smcr_email.password_from_settings(saved), 'test-password')


class DesktopLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        loader = importlib.machinery.SourceFileLoader('smcr_email_app_test', str(ROOT / 'standalone/app.pyw'))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        cls.module = importlib.util.module_from_spec(spec)
        loader.exec_module(cls.module)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.environment = patch.dict(os.environ, {'LOCALAPPDATA': self.temp.name})
        self.environment.start()
        self.app = self.module.App()
        self.app.withdraw()

    def tearDown(self):
        for task, label in self.app.mail_tasks:
            task.thread.join(timeout=5)
        self.app.destroy()
        self.environment.stop()
        self.temp.cleanup()

    def simulate_result(self, state):
        self.app.job = Mock()
        self.app.job.poll.return_value = {'state': state, 'exited': True, 'phase': state,
            'completed': 4, 'total': 4, 'log': 'modo.log', 'batch_dir': 'renders', 'error': 'Test render error'}
        self.app.render_mail = (SETTINGS, 'test-password', dict(CONTEXT), time.monotonic())
        self.app.poll_job()

    def test_completion_queues_exactly_one_email(self):
        with patch('smcr_email.send_email') as send:
            self.simulate_result('complete')
            self.assertEqual(len(self.app.mail_tasks), 1)
            task = self.app.mail_tasks[0][0]
            task.thread.join(timeout=5)
            self.assertIsNone(self.app.render_mail)
            send.assert_called_once()
            self.app.poll_email()
            self.assertIn('accepted by mail server', self.app.mail_status.get())

    def test_error_is_queued_before_the_error_dialog(self):
        with patch('smcr_email.send_email') as send, patch.object(self.module.messagebox, 'showerror') as alert:
            alert.side_effect = lambda *args: self.assertEqual(len(self.app.mail_tasks), 1)
            self.simulate_result('failed')
            self.app.mail_tasks[0][0].thread.join(timeout=5)
            self.assertEqual(send.call_args.args[3]['state'], 'failed')
            alert.assert_called_once()

    def test_cancel_does_not_email(self):
        with patch('smcr_email.send_email') as send:
            self.simulate_result('cancelled')
            send.assert_not_called()
            self.assertEqual(self.app.mail_tasks, [])

    def test_email_dialog_constructs_without_sending(self):
        with patch('smcr_email.send_email') as send:
            dialog = self.module.show_email_settings(self.app)
            dialog.withdraw()
            self.app.update_idletasks()
            self.assertEqual(dialog.title(), 'Email Notifications')
            dialog.destroy()
            send.assert_not_called()


if __name__ == '__main__':
    unittest.main()
