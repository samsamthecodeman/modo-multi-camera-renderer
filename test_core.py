import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'MultiCameraRender', 'scripts'))
from smcr_core import run_batch, readable_name, unique_names, create_render_folder, validate

CAMERAS = [{'id': 'camera1', 'name': 'Camera'}, {'id': 'camera2', 'name': 'Camera'}]


class Backend:
    def __init__(self, fail_at=None, restore_errors=None):
        self.state = {'camera': 'original', 'range': (10, 20, 1)}
        self.calls = []
        self.fail_at = fail_at
        self.restore_errors = restore_errors or []

    def preflight(self, cameras):
        pass

    def snapshot(self):
        return dict(self.state)

    def set_range(self, *args):
        self.state['range'] = args

    def render_camera(self, identity, directory):
        self.state['camera'] = identity
        self.calls.append(identity)
        if len(self.calls) == self.fail_at:
            raise RuntimeError('cancelled by host')

    def restore(self, snapshot):
        self.state = snapshot
        return self.restore_errors


class BatchTests(unittest.TestCase):
    def test_range_and_camera_validation(self):
        with tempfile.TemporaryDirectory() as folder:
            for args in [(10, 1, 1, CAMERAS, folder), (1, 5, 0, CAMERAS, folder),
                         (1, 5, 1, [], folder), (1, 5, 1, CAMERAS, 'relative'),
                         (1.5, 5, 1, CAMERAS, folder), (1, 5, 1, CAMERAS * 2, folder)]:
                with self.subTest(args=args), self.assertRaises(ValueError):
                    validate(*args)

    def test_step_count_and_original_state(self):
        with tempfile.TemporaryDirectory() as folder:
            backend = Backend()
            original = dict(backend.state)
            result = run_batch(backend, -3, 4, 2, CAMERAS, folder)
            with open(os.path.join(result, 'batch.json')) as stream:
                manifest = json.load(stream)
            self.assertEqual(manifest['frames_per_camera'], 4)
            self.assertEqual(manifest['state'], 'complete')
            self.assertEqual(backend.state, original)
            self.assertNotEqual(manifest['cameras'][0]['folder'], manifest['cameras'][1]['folder'])

    def test_cancel_stops_remaining_cameras_and_restores(self):
        with tempfile.TemporaryDirectory() as folder:
            backend = Backend(fail_at=1)
            original = dict(backend.state)
            with self.assertRaisesRegex(RuntimeError, 'cancelled by host'):
                run_batch(backend, 1, 5, 1, CAMERAS, folder)
            self.assertEqual(backend.calls, ['camera1'])
            self.assertEqual(backend.state, original)
            with open(os.path.join(folder, os.listdir(folder)[0], 'batch.json')) as stream:
                self.assertEqual(json.load(stream)['state'], 'stopped')

    def test_restore_failure_is_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(RuntimeError, 'settings could not all be restored'):
                run_batch(Backend(restore_errors=['locked channel']), 1, 1, 1, CAMERAS, folder)

    def test_repeated_batches_use_new_directories(self):
        with tempfile.TemporaryDirectory() as folder:
            a = run_batch(Backend(), 1, 1, 1, CAMERAS, folder)
            b = run_batch(Backend(), 1, 1, 1, CAMERAS, folder)
            self.assertNotEqual(a, b)

    def test_readable_names_are_safe_and_keep_spaces_and_unicode(self):
        self.assertEqual(readable_name('CAM 01 - Orbit'), 'CAM 01 - Orbit')
        self.assertEqual(readable_name('Caf\u00e9'), 'Caf\u00e9')
        self.assertEqual(readable_name('CON.jpg'), '_CON.jpg')
        self.assertEqual(readable_name('   '), 'Scene')
        for label in ('../Camera', 'CON', 'AUX', 'a\\b:c', 'a/b', 'a{b}', 'trail. '):
            result = readable_name(label)
            self.assertNotRegex(result, r'[<>:"/\\|?*{}]')
            self.assertFalse(result.endswith(('.', ' ')))

    def test_scene_folder_and_camera_names_are_readable_and_never_overwrite(self):
        cameras = [{'id':'1','name':'CAM 01 - Orbit'}, {'id':'2','name':'cam 01 - orbit'},
                   {'id':'3','name':'batch.json'}, {'id':'4','name':'batch.json.tmp'}]
        with tempfile.TemporaryDirectory() as folder:
            first = run_batch(Backend(),1,1,1,cameras,folder,scene_name='Product Demo')
            marker = os.path.join(first,'keep.txt')
            with open(marker,'w') as stream:
                stream.write('previous render')
            second = run_batch(Backend(),1,1,1,cameras,folder,scene_name='Product Demo')
            self.assertEqual(os.path.basename(first),'Product Demo')
            self.assertEqual(os.path.basename(second),'Product Demo_02')
            self.assertTrue(os.path.isfile(marker))
            with open(os.path.join(first,'batch.json')) as stream:
                manifest=json.load(stream)
            names=[os.path.basename(c['folder']) for c in manifest['cameras']]
            self.assertEqual(names,['CAM 01 - Orbit','cam 01 - orbit_02','batch.json_02','batch.json.tmp_02'])
            self.assertEqual(manifest['scene_name'],'Product Demo')

    def test_sanitized_duplicate_output_names_get_short_suffixes(self):
        names=unique_names([{'id':'1','name':'Color/Beauty'},{'id':'2','name':'Color:Beauty'},
                            {'id':'3','name':'COLOR_BEAUTY'}], 'Output')
        self.assertEqual(list(names.values()),['Color_Beauty','Color_Beauty_02','COLOR_BEAUTY_03'])

    def test_concurrent_folder_reservations_are_unique(self):
        from concurrent.futures import ThreadPoolExecutor
        with tempfile.TemporaryDirectory() as folder:
            with ThreadPoolExecutor(max_workers=8) as pool:
                paths=list(pool.map(lambda _:create_render_folder(folder,'Demo'),range(16)))
            self.assertEqual(len(set(paths)),16)
            self.assertTrue(all(os.path.isdir(path) for path in paths))


if __name__ == '__main__':
    unittest.main()
