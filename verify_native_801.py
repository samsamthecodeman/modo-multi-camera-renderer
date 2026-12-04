"""Exercise native window commands in a disposable Modo GUI process."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root / 'standalone'))
from runner import discover_modo, command_quote

executable = Path('C:/Program Files/Luxology/modo/801_SP5/modo_cl.exe')
(root / '.build').mkdir(exist_ok=True)
directory = Path(tempfile.mkdtemp(prefix='native-ui_', dir=root / '.build'))
result = directory / 'result.json'
script = directory / 'probe.py'
script.write_text('''#python
import json
import traceback
import lx
import smcr_commands as commands
commands.smcr_updates.startup_enabled = lambda: False
commands.modo.dialogs.alert = lambda *args, **kwargs: None
result = {}
try:
    import smcr_legacy_ui
    content = smcr_legacy_ui.open_panel(show=False)
    assert b'Check for Updates' in content
    assert b'user.value smcr.sceneName ?' in content
    assert b'New batch folder / camera / render outputs' not in content
    result['native_form_config_imported'] = True
    choose = commands.Choose()
    choose.arguments = ['all']
    choose.execute()
    result['camera_selection_command'] = True
    entries = commands.settings()[3]
    assert len(entries) == 1, entries
    commands.value('imageFormat', 'jpg')
    commands.value('overrideResolution', 1)
    commands.value('width', 32)
    commands.value('height', 24)
    assert commands.render_options() == {'output_format': 'JPG', 'resolution': (32, 24)}
    commands.ModoBackend(**commands.render_options()).preflight(entries)
    result['native_settings_validated'] = True
    import smcr_legacy_ui
    result['palette_defined'] = bool(smcr_legacy_ui._window)
    launches = []
    commands.launch_helper = lambda *args: launches.append(args)
    commands.Updates().execute()
    assert launches == [('--updates-native', commands.smcr_updates.VERSION)], launches
    result['update_command_launched'] = True
    commands.smcr_updates.startup_enabled = lambda: True
    commands._updates_checked = False
    commands.smcr_legacy_ui = smcr_legacy_ui
    original_open = smcr_legacy_ui.open_panel
    smcr_legacy_ui.open_panel = lambda: None
    commands.Open().execute()
    commands.Open().execute()
    smcr_legacy_ui.open_panel = original_open
    assert launches.count(('--updates-startup-native', commands.smcr_updates.VERSION)) == 1, launches
    result['startup_check_once_when_enabled'] = True
except BaseException:
    result['error'] = traceback.format_exc()
with open(''' + repr(str(result)) + ''', 'w') as stream:
    json.dump(result, stream, indent=2)
lx.eval('!app.quit')
''', encoding='utf-8')
config = ET.Element('configuration')
ET.SubElement(config, 'import').text = (executable.parent / 'resrc').as_posix()
ET.SubElement(config, 'import').text = (root / 'MultiCameraRender/scripts').as_posix()
ET.SubElement(config, 'import').text = (root / 'MultiCameraRender/ui801.cfg').as_posix()
config_file = directory / 'config.cfg'
ET.ElementTree(config).write(config_file, encoding='utf-8', xml_declaration=True)
execution = subprocess.run([str(executable), '-dbon:noconfig', '-config:' + str(config_file)],
    input='@' + command_quote(script) + '\n', text=True, capture_output=True, timeout=40,
    creationflags=subprocess.CREATE_NO_WINDOW)
assert result.is_file(), execution.stdout + execution.stderr
data = json.loads(result.read_text())
assert 'error' not in data, data
print(json.dumps(data, indent=2))
