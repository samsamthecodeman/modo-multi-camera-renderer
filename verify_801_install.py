"""Verify Modo 801 discovers the kit and built-in script alias from a clean installation."""
from pathlib import Path
import json
import shutil
import subprocess
import tempfile
ROOT=Path(__file__).resolve().parent
work=Path(tempfile.mkdtemp(prefix='install801_',dir=ROOT/'.build'))
kit=work/'content/Kits/MultiCameraRender'
shutil.copytree(ROOT/'MultiCameraRender',kit,ignore=shutil.ignore_patterns('__pycache__','*.pyc','*.exe'))
prefs=work/'prefs';prefs.mkdir()
user=work/'user';user.mkdir()
report=work/'report.json'
script=work/'probe.py'
script.write_text('#python\nimport json,lx,traceback\nr={}\ntry:\n'
 ' lx.eval("@smcr.legacy choose all")\n import smcr_commands\n'
 ' r["selected"]=len(smcr_commands.settings()[3])\n'
 ' r["alias_works"]=True\n'
 'except:r["error"]=traceback.format_exc()\n'
 'r["imports"]=[lx.service.Platform().ImportPathByIndex(i) for i in range(lx.service.Platform().ImportPathCount())]\n'
 'r["kits"]=lx.eval("query platformservice path.path ? kits")\n'
 'with open('+repr(str(report))+',"w") as f:json.dump(r,f,indent=2)\n'
 'lx.eval("!app.quit")\n')
execution=subprocess.run(['C:/Program Files/Luxology/modo/801_SP5/modo_cl.exe','-dbon:noconfig',
 '-path:content='+str(work/'content'),'-path:user='+str(user),'-path:prefs='+str(prefs)],
 input='@{'+str(script)+'}\n',text=True,capture_output=True,timeout=40,creationflags=subprocess.CREATE_NO_WINDOW)
assert report.exists(),execution.stdout+execution.stderr
result=json.loads(report.read_text());assert 'error' not in result,result
print(json.dumps(result,indent=2))
