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

executable = Path(discover_modo()).with_name('modo.exe')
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
result = {}
try:
    lx.eval('attr.formPopover {smcr.menu:sheet}')
    result['menu_form_opened'] = True
    lx.eval('smcr.open')
    result['native_form_opened'] = True
    lx.eval('smcr.choose all')
    result['camera_selection_command'] = True
    lx.eval('layout.window smcr.window open:true')
    result['palette_opened'] = True
    launches = []
    commands.launch_helper = lambda *args: launches.append(args)
    lx.eval('smcr.updates')
    assert launches == [('--updates-native', commands.smcr_updates.VERSION)], launches
    result['update_command_launched'] = True
    commands.smcr_updates.startup_enabled = lambda: True
    commands._updates_checked = False
    lx.eval('smcr.open')
    lx.eval('smcr.open')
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
ET.SubElement(config, 'import').text = root.as_posix()
config_file = directory / 'config.cfg'
ET.ElementTree(config).write(config_file, encoding='utf-8', xml_declaration=True)
startup = subprocess.STARTUPINFO()
startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
startup.wShowWindow = subprocess.SW_HIDE
process = subprocess.Popen([str(executable), '-dbon:noconfig', '-config:' + str(config_file),
                            '-cmdlate:@' + command_quote(script)], startupinfo=startup)
try:
    process.wait(timeout=60)
    data = json.loads(result.read_text())
    assert 'error' not in data, data
    assert all(data.get(name) for name in ('menu_form_opened', 'native_form_opened', 'camera_selection_command', 'palette_opened', 'update_command_launched', 'startup_check_once_when_enabled')), data
    print(json.dumps(data, indent=2))
finally:
    if process.poll() is None:
        process.terminate()
        process.wait(timeout=15)
