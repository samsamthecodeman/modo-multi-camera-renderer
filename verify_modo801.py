"""End-to-end checks against Modo 801 SP5 and the Python 2.7 adapter."""
import hashlib
import json
import struct
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET
ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / 'standalone'), str(ROOT)]
from runner import HeadlessJob, command_quote
from verify_headless import wait
EXE = Path('C:/Program Files/Luxology/modo/801_SP5/modo_cl.exe')
WORK = ROOT / '.build/verify-801'
WORK.mkdir(parents=True, exist_ok=True)
SCENE = WORK / 'two cameras 801.lxo'
config = ET.Element('configuration')
ET.SubElement(config, 'import').text = (EXE.parent / 'resrc').as_posix()
CONFIG = WORK / 'config.cfg'
ET.ElementTree(config).write(CONFIG, encoding='utf-8', xml_declaration=True)
probe = WORK / 'create.py'
probe.write_text('#python\nimport sys\nsys.path.insert(0,' + repr(str(ROOT / 'MultiCameraRender/scripts')) + ')\n'
    'import lx\nimport smcr_legacy_host as modo\nlx.eval("scene.new")\nlx.eval("item.create camera")\n'
    's = modo.Scene()\ns.renderItem.channel("resX").set(16)\ns.renderItem.channel("resY").set(16)\n'
    's.renderItem.channel("aa").set("s1")\ns.renderItem.channel("first").set(1)\n'
    's.renderItem.channel("last").set(3)\ns.renderItem.channel("step").set(2)\n'
    'lx.eval(' + repr('!scene.saveAs ' + command_quote(SCENE) + ' $LXOB false') + ')\nlx.eval("!app.quit")\n')
result = subprocess.run([str(EXE), '-dbon:noconfig', '-config:' + str(CONFIG)],
    input='@' + command_quote(probe) + '\n', text=True, capture_output=True, timeout=40,
    creationflags=subprocess.CREATE_NO_WINDOW)
assert SCENE.is_file(), result.stdout + result.stderr
before = hashlib.sha256(SCENE.read_bytes()).hexdigest()
info = wait(HeadlessJob(EXE, SCENE))['scene_info']
assert len(info['cameras']) == 2 and info['headless'], info
assert (info['first'], info['last'], info['step']) == (1, 3, 2), info
print('801 scene inspection passed', flush=True)
for fmt, suffix in [('PNG', 'png'), ('JPG', 'jpg')]:
    state = wait(HeadlessJob(EXE, SCENE, 'render', first=1, last=3, step=2,
        cameras=[c['id'] for c in info['cameras']], output=str(WORK/'renders'),
        output_format=fmt, resolution=(32, 24), scene_name='Product Demo ' + fmt))
    assert Path(state['batch_dir']).name.startswith('Product Demo '+fmt),state
    images = list(Path(state['batch_dir']).rglob('*.' + suffix))
    assert all(not image.name.startswith('c_') for image in images),images
    assert all(not image.parent.name.startswith('c_') for image in images),images
    assert len(images) == 8, (state, images)
    for image in images:
        data=image.read_bytes()
        if suffix=='png':
            size=struct.unpack('>II',data[16:24])
        else:
            offset=2
            while offset<len(data):
                assert data[offset]==255
                marker=data[offset+1];offset+=2
                length=int.from_bytes(data[offset:offset+2],'big')
                if marker in (0xC0,0xC1,0xC2):
                    height,width=struct.unpack('>HH',data[offset+3:offset+7]);size=(width,height);break
                offset+=length
            else:raise AssertionError('No JPEG frame header')
        assert size==(32,24),(image,size)
    manifest=json.loads((Path(state['batch_dir'])/'batch.json').read_text())
    assert manifest['restore_errors']==[],manifest
    assert state['completed'] == 4, state
    print('801 ' + fmt + ': 2 cameras x 2 frames, 8 images', flush=True)
assert hashlib.sha256(SCENE.read_bytes()).hexdigest() == before
print('801 source scene unchanged', flush=True)
