"""Verify the legacy helper handoff without sending email."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT/'standalone'),str(ROOT/'MultiCameraRender/scripts')]
import smcr_email
import smcr_legacy_email
from notification_helper import deliver


class LegacyNotifications(unittest.TestCase):
    def test_completion_and_failure_use_modern_sender_without_secret_in_job(self):
        for state in ('complete','failed'):
            with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ,LOCALAPPDATA=folder):
                settings=dict(smcr_email.DEFAULTS,enabled=True,host='smtp.example.invalid',username='artist',
                              sender='artist@example.com',recipient='artist@example.com',password_encrypted='encrypted')
                job=Path(folder)/'job.json';result=Path(folder)/'result.json'
                snapshot={k:v for k,v in settings.items() if k!='password_encrypted'}
                job.write_text(json.dumps({'settings':snapshot,'context':{'scene':'test.lxo'},
                    'status':{'state':state},'result_path':str(result)}))
                self.assertNotIn('encrypted',job.read_text())
                with patch.object(smcr_email,'load_settings',return_value=settings), \
                     patch.object(smcr_email,'password_from_settings',return_value='secret'), \
                     patch.object(smcr_email,'send_email') as send:
                    deliver(job)
                    self.assertEqual(send.call_args.args[3]['state'],state)
                self.assertEqual(json.loads(result.read_text())['state'],'sent')
                self.assertFalse(job.exists())
                self.assertNotIn('secret',result.read_text())

    def test_changed_account_prevents_sending(self):
        with tempfile.TemporaryDirectory() as folder:
            job=Path(folder)/'job.json';result=Path(folder)/'result.json'
            settings=dict(smcr_email.DEFAULTS,enabled=True,host='old.example.invalid')
            job.write_text(json.dumps({'settings':settings,'context':{},'status':{'state':'complete'},'result_path':str(result)}))
            with patch.object(smcr_email,'load_settings',return_value=dict(settings,host='new.example.invalid')), \
                 patch.object(smcr_email,'send_email') as send:
                deliver(job)
                send.assert_not_called()
            self.assertEqual(json.loads(result.read_text())['state'],'failed')

    def test_legacy_events_and_password_requirement(self):
        settings={'enabled':True,'on_complete':True,'on_error':True,'username':'artist'}
        for state in ('complete','failed'):
            self.assertTrue(smcr_legacy_email.notification_needed(settings,{'state':state}))
        self.assertFalse(smcr_legacy_email.notification_needed(settings,{'state':'cancelled'}))
        with self.assertRaises(ValueError):
            smcr_legacy_email.validate_settings(settings,'')


if __name__=='__main__':unittest.main()
