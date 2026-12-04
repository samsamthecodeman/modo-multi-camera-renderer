"""Render planning and transactional execution; independent of the Modo runtime."""
import hashlib
import json
import os
import re
import uuid
from smcr_compat import replace
from datetime import datetime


FORMAT_CHOICES = (('Use scene settings', ''), ('PNG', 'PNG'), ('JPG (JPEG)', 'JPG'))


def validate_render_options(output_format='', resolution=None):
    if output_format not in [code for label, code in FORMAT_CHOICES]:
        raise ValueError('Choose Use scene settings, PNG, or JPG.')
    if resolution is not None:
        if (not isinstance(resolution, (tuple, list)) or len(resolution) != 2
                or any(type(v) is not int or v < 1 or v > 32768 for v in resolution)):
            raise ValueError('Width and height must be whole numbers from 1 to 32768 pixels.')
        resolution = tuple(resolution)
    return {'output_format': output_format, 'resolution': resolution}


def safe_name(name, identity):
    name = re.sub(r'[^A-Za-z0-9_.-]+', '_', name).strip(' ._')[:64] or 'item'
    # A prefix also makes Windows reserved names (CON, AUX, etc.) safe.
    return 'c_' + name + '_' + hashlib.sha256(identity.encode('utf-8')).hexdigest()[:10]


def validate(first, last, step, cameras, directory):
    if any(type(value) is not int for value in (first, last, step)):
        raise ValueError('Frame values must be whole numbers.')
    if last < first:
        raise ValueError('Last frame must be greater than or equal to first frame.')
    if step < 1:
        raise ValueError('Frame step must be at least 1.')
    if not cameras:
        raise ValueError('Check at least one camera. Use Refresh Cameras after changing scenes.')
    if len(set(c['id'] for c in cameras)) != len(cameras):
        raise ValueError('The camera list contains duplicate IDs.')
    directory = os.path.expanduser(directory.strip())
    if not os.path.isabs(directory):
        raise ValueError('Choose an absolute output folder.')
    if any(c in directory for c in '{}\r\n\x00'):
        raise ValueError('Output folder cannot contain braces, line breaks, or null characters.')
    return os.path.abspath(directory)


def run_batch(backend, first, last, step, cameras, directory, progress=None):
    """Backend owns host-specific changes. Always attempt every restoration."""
    directory = validate(first, last, step, cameras, directory)
    backend.preflight(cameras)
    snapshot = backend.snapshot()
    run_dir = os.path.join(directory, 'batch_' + datetime.now().strftime('%Y%m%d_%H%M%S') + '_' + uuid.uuid4().hex[:8])
    os.makedirs(run_dir)  # Never reuse another batch's filenames.
    manifest = {'first': first, 'last': last, 'step': step,
                'frames_per_camera': (last - first) // step + 1,
                'state': 'running', 'cameras': [], 'restore_errors': [],
                'render_options': getattr(backend, 'render_options', {})}
    failure = None
    try:
        if progress:
            progress({'event': 'batch_started', 'batch_dir': run_dir})
        backend.set_range(first, last, step)
        for camera in cameras:
            target = os.path.join(run_dir, safe_name(camera['name'], camera['id']))
            os.makedirs(target)
            record = dict(camera, folder=target, state='rendering')
            manifest['cameras'].append(record)
            _write_manifest(run_dir, manifest)
            backend.render_camera(camera['id'], target)
            record['state'] = 'complete'
            _write_manifest(run_dir, manifest)
        manifest['state'] = 'complete'
    except BaseException as error:
        failure = error
        manifest['state'] = 'stopped'
        manifest['error'] = str(error)
        if manifest['cameras'] and manifest['cameras'][-1]['state'] == 'rendering':
            manifest['cameras'][-1]['state'] = 'stopped'
    finally:
        try:
            manifest['restore_errors'] = backend.restore(snapshot)
        except Exception as error:
            manifest['restore_errors'] = [str(error)]
        if manifest['restore_errors']:
            manifest['state'] = 'restore_failed'
        _write_manifest(run_dir, manifest)
    if failure is not None:
        raise RuntimeError('Batch stopped: {0}\nCompleted files and batch.json: {1}{2}'.format(
            failure, run_dir, '\nRestore errors: ' + '; '.join(manifest['restore_errors']) if manifest['restore_errors'] else ''))
    if manifest['restore_errors']:
        raise RuntimeError('Render finished, but settings could not all be restored: {0}\nSee {1}'.format(
            '; '.join(manifest['restore_errors']), run_dir))
    return run_dir


def _write_manifest(directory, manifest):
    target = os.path.join(directory, 'batch.json')
    temporary = target + '.tmp'
    with open(temporary, 'w') as stream:
        json.dump(manifest, stream, indent=2, ensure_ascii=True)
    replace(temporary, target)
