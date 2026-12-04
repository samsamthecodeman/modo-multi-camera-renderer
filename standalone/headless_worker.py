"""Executed inside modo_cl, never by the standalone app's Python runtime."""
import json
import os
import sys
import traceback
import io

import lx


def run(job_path):
    with io.open(job_path, encoding='utf-8') as stream:
        job = json.load(stream)
    status_path = job['status']
    if sys.version_info[0] < 3:
        with open(status_path, 'w') as stream:
            json.dump({'state': 'failed', 'phase': 'Unsupported Modo version',
                       'completed': 0,
                       'error': 'This release requires Modo with Python 3. Modo 801 uses Python 2.7 and is not supported. Modo 17.1v1 on Windows is the tested version.'}, stream)
        return
    status = {'state': 'running', 'phase': 'Opening scene', 'completed': 0}

    def report(**changes):
        status.update(changes)
        temporary = status_path + '.tmp'
        with open(temporary, 'w', encoding='utf-8') as stream:
            json.dump(status, stream, ensure_ascii=True)
        os.replace(temporary, status_path)

    try:
        import modo
        import importlib.util
        report()
        scripts = os.path.dirname(job['plugin_dir'])
        # Installed kits may have already imported an older module with the same
        # name. Load this job's exact bundled sources, including their dependencies.
        def load(name, filename):
            spec = importlib.util.spec_from_file_location(name, os.path.join(scripts, filename))
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
            return module

        core = load('smcr_core', 'smcr_core.py')
        adapter = load('smcr_headless_backend', 'smcr_backend.py')
        lx.eval('!scene.open ' + adapter.quote(job['scene']) + ' normal')
        scene = modo.Scene()
        headless = bool(lx.eval('query platformservice isheadless ?'))
        if not headless:
            raise RuntimeError('This worker requires Modo command-line mode.')
        entries = [{'id': c.id, 'name': c.name} for c in scene.cameras]
        render = scene.renderItem
        info = {'cameras': entries, 'first': int(render.channel('first').get()),
                'last': int(render.channel('last').get()), 'step': int(render.channel('step').get()),
                'headless': headless, 'scene': job['scene'],
                'width': int(render.channel('resX').get()), 'height': int(render.channel('resY').get())}
        if job['mode'] == 'inspect':
            report(state='complete', phase='Scene ready', scene_info=info)
            return
        wanted = set(job['cameras'])
        selected = [c for c in entries if c['id'] in wanted]
        if wanted != set(c['id'] for c in selected):
            raise ValueError('Scene cameras changed. Open the scene again to refresh its cameras.')
        first, last, step = job['first'], job['last'], job['step']
        total = ((last - first) // step + 1) * len(selected) if step > 0 else 0

        class Backend(adapter.ModoBackend):
            def render_camera(self, identity, directory):
                camera_name = next(c['name'] for c in selected if c['id'] == identity)
                for frame in range(first, last + 1, step):
                    report(phase='Rendering', camera=camera_name, frame=frame, total=total)
                    self.set_range(frame, frame, 1)
                    super(Backend, self).render_camera(identity, directory)
                    report(completed=status['completed'] + 1)

        def progress(event):
            report(batch_dir=event['batch_dir'])

        output = core.run_batch(Backend(output_format=job.get('output_format', ''),
                                        resolution=job.get('resolution')), first, last, step, selected, job['output'], progress=progress)
        report(state='complete', phase='Render complete', batch_dir=output, total=total)
    except BaseException as error:
        report(state='failed', phase='Failed', error=str(error), traceback=traceback.format_exc())


if __name__ == '__main__':
    try:
        run(SMCR_JOB)
    finally:
        # The loaded scene is disposable. No scene.save command is issued.
        lx.eval('!app.quit')
