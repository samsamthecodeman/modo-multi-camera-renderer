"""Exercise the actual Modo 801 palette-opening command in a disposable GUI."""
import json
from pathlib import Path
import subprocess
import tempfile
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parent
work=Path(tempfile.mkdtemp(prefix='palette801_',dir=ROOT/'.build'))
report=work/'result.json'
script=work/'probe.py'
script.write_text('#python\nimport json,lx,traceback\nimport smcr_commands as commands\n'
 'import smcr_legacy_ui\nr={}\ntry:\n'
 ' commands.initialize()\n smcr_legacy_ui.open_panel()\n r["palette_opened"]=True\n'
 ' smcr_legacy_ui.open_panel()\n r["palette_refreshed"]=True\n'
 'except:r["error"]=traceback.format_exc()\n'
 'with open('+repr(str(report))+',"w") as f:json.dump(r,f,indent=2)\n'
 'lx.eval("!app.quit")\n')
exe=Path('C:/Program Files/Luxology/modo/801_SP5/modo.exe')
config=ET.Element('configuration')
for path in (exe.parent/'resrc',ROOT/'MultiCameraRender/scripts'):
 ET.SubElement(config,'import').text=path.as_posix()
commands=ET.SubElement(config,'atom',type='StartupCommands')
ET.SubElement(commands,'list',type='Command').text='@{'+str(script)+'}'
config_file=work/'config.cfg';ET.ElementTree(config).write(config_file,encoding='utf-8',xml_declaration=True)
startup=subprocess.STARTUPINFO();startup.dwFlags|=subprocess.STARTF_USESHOWWINDOW;startup.wShowWindow=subprocess.SW_HIDE
process=subprocess.Popen([str(exe),'-dbon:noconfig','-config:'+str(config_file)],startupinfo=startup)
try:
 process.wait(timeout=40)
 data=json.loads(report.read_text());assert 'error' not in data,data
 assert data.get('palette_opened') and data.get('palette_refreshed'),data
 print(json.dumps(data,indent=2))
finally:
 if process.poll() is None:
  process.terminate();process.wait(timeout=15)
