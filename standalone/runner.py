"""Launch and monitor one isolated Modo command-line process without a shell."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent.parent))


def discover_modo():
    candidates = []
    for base in (Path(os.environ.get('PROGRAMFILES', 'C:/Program Files')),
                 Path('C:/Program Files/Luxology')):
        if base.is_dir():
            candidates.extend(base.glob('Modo*/modo/modo_cl.exe'))
            candidates.extend(base.glob('modo*/modo_cl.exe'))
            candidates.extend(base.glob('modo/*/modo_cl.exe'))
    return str(sorted(set(candidates), reverse=True)[0]) if candidates else ''


def command_quote(value):
    value = str(value)
    if any(c in value for c in '{}\r\n\x00'):
        raise ValueError('Paths cannot contain braces, line breaks, or null characters.')
    return '{' + value + '}'


class HeadlessJob:
    def __init__(self, executable, scene, mode='inspect', *, first=1, last=1, step=1,
                 cameras=(), output='', saved_config=False, work_root=None,
                 output_format='', resolution=None, scene_name='Scene'):
        executable = Path(executable).resolve()
        if executable.name.lower() != 'modo_cl.exe' or not executable.is_file():
            raise ValueError('Choose your installed modo_cl.exe, not modo.exe.')
        scene = Path(scene).resolve()
        if not scene.is_file():
            raise ValueError('Choose a saved Modo scene file.')
        if mode not in ('inspect', 'render'):
            raise ValueError('Unknown job mode.')
        command_quote(scene)
        if mode == 'render':
            sys.path.insert(0, str(ROOT / 'MultiCameraRender/scripts'))
            from smcr_core import validate, validate_render_options
            validate_render_options(output_format, resolution)
            validate(first, last, step, [{'id': c} for c in cameras], output)
        self.directory = Path(tempfile.mkdtemp(prefix='smcr_', dir=work_root))
        self.status_path = self.directory / 'status.json'
        self.log_path = self.directory / 'modo.log'
        self.process = None
        self.cancelled = False
        self.latest = {'state': 'running', 'phase': 'Starting Modo', 'completed': 0}
        self._cancel_manifest_done = False
        job = {'mode': mode, 'scene': str(scene), 'first': first, 'last': last, 'step': step,
               'cameras': list(cameras), 'output': output, 'scene_name': scene_name,
               'output_format': output_format, 'resolution': resolution, 'status': str(self.status_path),
               'plugin_dir': str(ROOT / 'MultiCameraRender/scripts/lxserv')}
        job_path = self.directory / 'job.json'
        job_path.write_text(json.dumps(job), encoding='utf-8')
        worker = ROOT / 'standalone/headless_worker.py'
        bootstrap = self.directory / 'bootstrap.py'
        bootstrap.write_text('#python\nimport sys\nif not getattr(sys, "argv", None):\n    sys.argv = ["modo"]\nimport runpy\nrunpy.run_path(' + 'u' + ascii(str(worker)) +
                             ', init_globals={"SMCR_JOB": ' + 'u' + ascii(str(job_path)) +
                             '}, run_name="__main__")\n', encoding='utf-8')
        command = '@' + command_quote(bootstrap) + '\n'
        args = [str(executable), '-dbon:noconfig']
        if not saved_config:
            config = ET.Element('configuration')
            # Keep a clean worker independent of unrelated installed-kit startup
            # callbacks. Scenes requiring those kits can use saved_config=True.
            for folder in (executable.parent / 'resrc',):
                if folder.is_dir():
                    ET.SubElement(config, 'import').text = folder.as_posix()
            config_path = self.directory / 'headless.cfg'
            ET.ElementTree(config).write(config_path, encoding='utf-8', xml_declaration=True)
            args.append('-config:' + str(config_path))
        self._log = self.log_path.open('wb')
        try:
            self.process = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=self._log,
                                            stderr=subprocess.STDOUT, shell=False,
                                            cwd=str(scene.parent), creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            self.process.stdin.write(command.encode('utf-8'))
            self.process.stdin.close()
        except BaseException:
            if self.process is not None and self.process.poll() is None:
                self.process.terminate()
            self._log.close()
            raise

    def poll(self):
        try:
            self.latest = json.loads(self.status_path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            pass
        code = self.process.poll()
        if code is not None:
            self._log.close()
            if self.cancelled:
                self.latest.update(state='cancelled', phase='Stopped')
                self._mark_cancelled()
            elif self.latest.get('state') not in ('complete', 'failed'):
                self.latest.update(state='failed', phase='Modo exited',
                                   error='Modo exited without a result (code {0}). Check the log for licensing, scene, or plug-in errors.'.format(code))
        return dict(self.latest, exited=code is not None, log=str(self.log_path))

    def stop(self):
        """Terminate only this app's worker. The source scene is never saved."""
        self.cancelled = True
        if self.process.poll() is None:
            self.process.terminate()

    def _mark_cancelled(self):
        if self._cancel_manifest_done:
            return
        self._cancel_manifest_done = True
        folder = self.latest.get('batch_dir')
        if not folder:
            return
        manifest = Path(folder) / 'batch.json'
        try:
            data = json.loads(manifest.read_text())
            if data.get('state') == 'running':
                data.update(state='cancelled', error='Stopped from the standalone app. The active frame may be incomplete.')
                for camera in data.get('cameras', []):
                    if camera.get('state') == 'rendering':
                        camera['state'] = 'cancelled'
                temporary = manifest.with_suffix('.json.tmp')
                temporary.write_text(json.dumps(data, indent=2), encoding='utf-8')
                os.replace(temporary, manifest)
        except (OSError, ValueError):
            pass
