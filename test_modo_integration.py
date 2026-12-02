#python
"""Run with Modo's -cmd switch; creates only a new disposable scene."""
import json
import os
import sys
import traceback
import lx
import modo

ROOT = lx.args()[0]
sys.path.insert(0, os.path.join(ROOT, 'MultiCameraRender', 'scripts', 'lxserv'))
report = {}
try:
    import smcr_plugin as plugin
    lx.eval('scene.new')
    scene = modo.Scene()
    lx.eval('item.create camera')
    scene.renderItem.channel('resX').set(16)
    scene.renderItem.channel('resY').set(16)
    scene.renderItem.channel('aa').set('s1')
    plugin.initialize()
    before = plugin.cameras()
    plugin.value(before[0]['key'], 1)
    report['camera_selection_retained'] = plugin.cameras()[0]['key'] == before[0]['key'] and bool(plugin.value(before[0]['key']))
    hints = plugin.CameraList().arg_UIValueHints(0)
    report['native_camera_controls'] = hints.uiv_FormCommandListCount()
    backend = plugin.ModoBackend()
    snapshot = backend.snapshot()
    selected = [dict(id=c.id, name=c.name) for c in scene.cameras]
    output = plugin.run_batch(backend, 1, 3, 2, selected, os.path.join(ROOT, 'verification-renders'))
    report['output'] = output
    report['restored'] = all(c.get() == original for c, original in snapshot['channels'])
    report['images'] = [os.path.join(folder, f) for folder, dirs, files in os.walk(output) for f in files if f.lower().endswith('.png')]
    report['passed'] = report['restored'] and report['camera_selection_retained'] and len(report['images']) == 8
except BaseException:
    report['error'] = traceback.format_exc()
finally:
    with open(os.path.join(ROOT, 'modo-integration-result.json'), 'w') as stream:
        json.dump(report, stream, indent=2)
    lx.eval('!app.quit')
