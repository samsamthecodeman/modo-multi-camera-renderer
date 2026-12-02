"""Verify native Modo email lifecycle hooks with a stub sender; never sends mail."""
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
work = Path(tempfile.mkdtemp(prefix='native-email_', dir=root / '.build'))
report = work / 'result.json'
probe = work / 'probe.py'
probe.write_text('''#python
import json
import traceback
import lx
import modo
import smcr_commands as commands
result = {}
try:
    lx.eval('scene.new')
    lx.eval('item.create camera')
    cameras = [{'id': c.id, 'name': c.name} for c in modo.Scene().cameras]
    commands.settings = lambda: (1, 3, 2, cameras, ''' + repr(str(work / 'renders')) + ''')
    settings = dict(commands.smcr_email.DEFAULTS, enabled=True, host='smtp.example.invalid',
                    username='test-user', sender='renders@example.com', recipient='artist@example.com')
    commands.smcr_email.load_settings = lambda: settings
    commands.smcr_email.password_from_settings = lambda config: 'test-only-password'
    messages = []
    commands.smcr_email.EmailTask = lambda config, password, context, status: messages.append((context, status))
    commands.modo.dialogs.alert = lambda *args, **kwargs: None
    commands.run_batch = lambda *args, **kwargs: ''' + repr(str(work / 'renders')) + '''
    commands.Render().execute()
    assert len(messages) == 1 and messages[0][1]['state'] == 'complete'
    assert messages[0][1]['completed'] == 4
    result['completion_notification'] = True
    def fail(*args, **kwargs):
        raise RuntimeError('Test disk error')
    commands.run_batch = fail
    try:
        commands.Render().execute()
    except RuntimeError:
        pass
    assert len(messages) == 2 and messages[1][1]['state'] == 'failed'
    assert messages[1][1]['error'] == 'Test disk error'
    assert commands._busy is False
    result['error_notification'] = True
    settings['enabled'] = False
    commands.run_batch = lambda *args, **kwargs: ''' + repr(str(work / 'renders')) + '''
    commands.Render().execute()
    assert len(messages) == 2
    result['disabled_sends_nothing'] = True
except BaseException:
    result['error'] = traceback.format_exc()
with open(''' + repr(str(report)) + ''', 'w') as stream:
    json.dump(result, stream, indent=2)
lx.eval('!app.quit')
''', encoding='utf-8')
executable = Path(discover_modo())
config = ET.Element('configuration')
ET.SubElement(config, 'import').text = (executable.parent / 'resrc').as_posix()
ET.SubElement(config, 'import').text = root.as_posix()
config_file = work / 'config.cfg'
ET.ElementTree(config).write(config_file, encoding='utf-8', xml_declaration=True)
subprocess.run([str(executable), '-dbon:noconfig', '-config:' + str(config_file)],
               input='@' + command_quote(probe) + '\n', text=True, capture_output=True,
               timeout=60, creationflags=subprocess.CREATE_NO_WINDOW)
data = json.loads(report.read_text())
assert 'error' not in data, data
assert len(data) == 3 and all(data.values()), data
print(json.dumps(data, indent=2))
