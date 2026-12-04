"""Verify native render options and restoration using disposable Modo scenes."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root / 'standalone'))
from runner import discover_modo, command_quote

(root / '.build').mkdir(exist_ok=True)
work = Path(tempfile.mkdtemp(prefix='native-render-settings_', dir=root / '.build'))
report = work / 'result.json'
probe = work / 'probe.py'
probe.write_text('''#python
import json
import traceback
import lx
import smcr_legacy_host as modo
import smcr_commands as commands
from smcr_backend import ModoBackend
from smcr_core import run_batch
result = {}
try:
    lx.eval('scene.new')
    commands.initialize()
    for encoded, expected in [('scene', ''), ('png', 'PNG'), ('jpg', 'JPG')]:
        commands.value('imageFormat', encoded)
        assert commands.render_options()['output_format'] == expected
    commands.value('overrideResolution', 1)
    commands.value('width', 32)
    commands.value('height', 24)
    options = commands.render_options()
    assert options == {'output_format': 'JPG', 'resolution': (32, 24)}, options
    commands.value('sceneName', 'Product Demo')
    assert commands.value('sceneName') == 'Product Demo'
    result['native_controls_mapped'] = True
    render = modo.Scene().renderItem
    render.channel('resX').set(16)
    render.channel('resY').set(16)
    render.channel('aa').set('s1')
    selected = [{'id': c.id, 'name': c.name} for c in modo.Scene().cameras]
    backend = ModoBackend(**options)
    originals = [c.get() for c in backend.channels()]
    run_batch(backend, 1, 1, 1, selected, ''' + repr(str(work / 'renders')) + ''')
    assert [c.get() for c in backend.channels()] == originals
    result['success_restores_settings'] = True
    class FailingBackend(ModoBackend):
        def render_camera(self, identity, directory):
            super(FailingBackend, self).render_camera(identity, directory)
            raise RuntimeError('Injected failure after settings changed')
    failing = FailingBackend(**options)
    try:
        run_batch(failing, 1, 1, 1, selected, ''' + repr(str(work / 'renders')) + ''')
    except RuntimeError as error:
        assert 'Injected failure' in str(error)
    else:
        raise AssertionError('Expected failure')
    assert [c.get() for c in failing.channels()] == originals
    result['error_restores_settings'] = True
except BaseException:
    result['error'] = traceback.format_exc()
with open(''' + repr(str(report)) + ''', 'w') as stream:
    json.dump(result, stream, indent=2)
lx.eval('!app.quit')
''', encoding='utf-8')
executable = Path('C:/Program Files/Luxology/modo/801_SP5/modo_cl.exe')
config = ET.Element('configuration')
ET.SubElement(config, 'import').text = (executable.parent / 'resrc').as_posix()
ET.SubElement(config, 'import').text = (root / 'MultiCameraRender/scripts').as_posix()
config_file = work / 'config.cfg'
ET.ElementTree(config).write(config_file, encoding='utf-8', xml_declaration=True)
execution = subprocess.run([str(executable), '-config:' + str(config_file)],
               input='@' + command_quote(probe) + '\n', text=True, capture_output=True,
               timeout=60, creationflags=subprocess.CREATE_NO_WINDOW)
assert report.exists(), execution.stdout + execution.stderr
data = json.loads(report.read_text())
assert 'error' not in data, data
assert len(data) == 3 and all(data.values()), data
print(json.dumps(data, indent=2))
