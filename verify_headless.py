"""End-to-end checks against installed Modo, using a disposable saved scene."""
import hashlib
import importlib.machinery
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'standalone'))
from runner import HeadlessJob, command_quote, discover_modo


def wait(job, timeout=120):
    deadline = time.monotonic() + timeout
    try:
        while time.monotonic() < deadline:
            status = job.poll()
            if status['exited']:
                if status['state'] != 'complete':
                    raise AssertionError(json.dumps(status) + '\n' + job.log_path.read_text(errors='replace'))
                return status
            time.sleep(0.1)
        raise TimeoutError('Modo worker exceeded test timeout. Log: ' + str(job.log_path))
    finally:
        if job.process.poll() is None:
            job.stop()
            job.process.wait(timeout=15)


def main():
    executable = Path(discover_modo())
    work = ROOT / 'verification-headless'
    work.mkdir(exist_ok=True)
    scene = work / 'two cameras test.lxo'
    config = ET.Element('configuration')
    ET.SubElement(config, 'import').text = (executable.parent / 'resrc').as_posix()
    config_file = work / 'fixture.cfg'
    ET.ElementTree(config).write(config_file, encoding='utf-8', xml_declaration=True)
    fixture = work / 'create_scene.py'
    fixture.write_text('#python\nimport lx\nimport modo\nlx.eval("scene.new")\n'
        'lx.eval("item.create camera")\ns = modo.Scene()\n'
        's.renderItem.channel("resX").set(16)\ns.renderItem.channel("resY").set(16)\n'
        's.renderItem.channel("aa").set("s1")\ns.renderItem.channel("first").set(1)\n'
        's.renderItem.channel("last").set(3)\ns.renderItem.channel("step").set(2)\n'
        'lx.eval(' + repr('!scene.saveAs ' + command_quote(scene) + ' $LXOB false') + ')\nlx.eval("!app.quit")\n', encoding='utf-8')
    result = subprocess.run([str(executable), '-dbon:noconfig', '-config:' + str(config_file)],
                            input='@' + command_quote(fixture) + '\n', text=True,
                            capture_output=True, timeout=90, creationflags=subprocess.CREATE_NO_WINDOW)
    if not scene.exists():
        raise AssertionError('Failed to create fixture: ' + result.stdout + result.stderr)
    original_hash = hashlib.sha256(scene.read_bytes()).hexdigest()
    inspect = HeadlessJob(executable, scene, work_root=work)
    inspected = wait(inspect)
    info = inspected['scene_info']
    assert info['headless'] and len(info['cameras']) == 2
    assert (info['first'], info['last'], info['step']) == (1, 3, 2)
    render = HeadlessJob(executable, scene, 'render', first=1, last=3, step=2,
                         cameras=[c['id'] for c in info['cameras']], output=str(work / 'renders'), work_root=work)
    rendered = wait(render)
    images = list(Path(rendered['batch_dir']).rglob('*.png'))
    assert len(images) == 8, images
    assert rendered['completed'] == rendered['total'] == 4
    assert hashlib.sha256(scene.read_bytes()).hexdigest() == original_hash
    assert inspect.process.poll() is not None and render.process.poll() is not None
    # Probe failure must return a readable result and exit, not leave a worker.
    invalid_scene = work / 'invalid.lxo'
    invalid_scene.write_text('Not a Modo scene', encoding='utf-8')
    failed = HeadlessJob(executable, invalid_scene, work_root=work)
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline and not failed.poll()['exited']:
        time.sleep(0.1)
    if failed.process.poll() is None:
        failed.stop()
        failed.process.wait(timeout=15)
        raise AssertionError('Invalid scene did not exit.')
    assert failed.poll()['state'] == 'failed'
    stopped = HeadlessJob(executable, scene, work_root=work)
    stopped.stop()
    stopped.process.wait(timeout=15)
    assert stopped.poll()['state'] == 'cancelled'
    # Instantiate the actual desktop layout without starting a render or saving preferences.
    loader = importlib.machinery.SourceFileLoader('smcr_app_test', str(ROOT / 'standalone/app.pyw'))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    app_module = importlib.util.module_from_spec(spec)
    loader.exec_module(app_module)
    app = app_module.App()
    app.withdraw()
    app.update_idletasks()
    assert app.title() == 'Multi-Camera Render'
    app.destroy()
    report = {'passed': True, 'modo': str(executable), 'headless': True,
              'camera_count': len(info['cameras']), 'rendered_camera_frames': rendered['completed'],
              'png_count': len(images), 'source_scene_unchanged': True,
              'workers_exited': True, 'invalid_scene_handled': True, 'stop_tested': True,
              'desktop_layout_instantiated': True, 'batch_dir': rendered['batch_dir']}
    (work / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
