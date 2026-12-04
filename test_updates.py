"""Update policy, network failure handling, UI, and opt-in startup checks."""
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
import urllib.error
import sys
ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / 'standalone'), str(ROOT / 'MultiCameraRender/scripts')]
import smcr_updates as updates
import update_settings as ui


def release(tag='v1.6.0', **fields):
    return io.BytesIO(json.dumps(dict(tag_name=tag, draft=False, prerelease=False, **fields)).encode())


class UpdateChecks(unittest.TestCase):
    def test_numeric_comparison_and_fixed_destination(self):
        with patch.object(updates.urllib.request, 'urlopen', return_value=release('v1.10.0', html_url='https://example.invalid')) as request:
            result = updates.check_latest('1.9.0')
        self.assertEqual(result['state'], 'update')
        self.assertEqual(result['url'], updates.REPOSITORY + '/releases/tag/v1.10.0')
        self.assertEqual(request.call_args.kwargs['timeout'], 10)
        self.assertNotIn('Authorization', request.call_args.args[0].headers)

    def test_equal_or_older_is_current(self):
        for tag in ('v1.5.0', 'v1.4.0'):
            self.assertEqual(updates.check_latest(opener=lambda *a, **k: release(tag))['state'], 'current')

    def test_invalid_and_prerelease_responses(self):
        for data in (b'not json', b'[]', b'{}', b'{"tag_name":"v1.6.0-beta"}',
                     b'{"tag_name":"v1.6.0","prerelease":true}', b'{"tag_name":"v1.6.0","draft":true}',
                     b'x' * (1024 * 1024 + 1)):
            self.assertEqual(updates.check_latest(opener=lambda *a, **k: io.BytesIO(data))['state'], 'error')

    def test_network_errors_are_recoverable(self):
        for error in (urllib.error.URLError('offline'), TimeoutError('timeout'),
                      urllib.error.HTTPError(updates.API_URL, 403, 'Rate limit', {}, None),
                      urllib.error.HTTPError(updates.API_URL, 404, 'Not found', {}, None)):
            with patch.object(updates.urllib.request, 'urlopen', side_effect=error):
                self.assertEqual(updates.check_latest()['state'], 'error')

    def test_preference_defaults_off_and_persists(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, LOCALAPPDATA=folder):
            self.assertFalse(updates.startup_enabled())
            updates.save_startup(True)
            self.assertTrue(updates.startup_enabled())
            updates.save_startup(False)
            self.assertFalse(updates.startup_enabled())
            updates.settings_path().write_text('{bad json')
            self.assertFalse(updates.startup_enabled())

    def test_thread_reports_result_without_blocking(self):
        with patch.object(updates, 'check_latest', return_value={'state': 'current'}):
            task = updates.UpdateTask()
            task.thread.join(timeout=2)
            self.assertEqual(task.poll(), {'state': 'current'})


class UpdateUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        loader = importlib.machinery.SourceFileLoader('update_app_test', str(ROOT / 'standalone/app.pyw'))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        cls.module = importlib.util.module_from_spec(spec)
        loader.exec_module(cls.module)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.environment = patch.dict(os.environ, LOCALAPPDATA=self.temp.name)
        self.environment.start()
        self.app = self.module.App()
        self.app.withdraw()

    def tearDown(self):
        for callback in self.app.tk.splitlist(self.app.tk.call('after', 'info')):
            self.app.after_cancel(callback)
        self.app.destroy()
        self.environment.stop()
        self.temp.cleanup()

    def drain(self):
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            self.app.update()
            time.sleep(0.02)

    def test_disabled_startup_performs_no_network(self):
        with patch.object(updates, 'UpdateTask') as task:
            ui.check_on_startup(self.app)
            task.assert_not_called()

    def test_manual_check_recovers_from_offline_and_opens_release_only_on_click(self):
        states = [{'state':'error', 'error':'Offline'}, {'state':'update', 'latest':'1.6.0',
                  'url':updates.REPOSITORY+'/releases/tag/v1.6.0'}]
        with patch.object(updates, 'check_latest', side_effect=states), patch.object(ui.webbrowser, 'open') as browser:
            dialog = ui.show_updates(self.app)
            self.drain()
            self.assertEqual(dialog.status.get(), 'Offline')
            self.assertEqual(str(dialog.release_button['state']), 'disabled')
            dialog.check()
            self.drain()
            self.assertIn('1.6.0', dialog.status.get())
            browser.assert_not_called()
            dialog.open_release()
            browser.assert_called_once_with(states[1]['url'])
            dialog.enabled.set(True)
            dialog.save()
            self.assertTrue(updates.startup_enabled())
            dialog.close()

    def test_startup_only_displays_new_version(self):
        updates.save_startup(True)
        for result in ({'state':'current'}, {'state':'error'}, {'state':'update'}):
            with patch.object(updates, 'check_latest', return_value=result), patch.object(ui, 'show_updates') as show:
                ui.check_on_startup(self.app)
                self.drain()
                self.assertEqual(show.call_count, int(result['state']=='update'))


if __name__ == '__main__':
    unittest.main()
