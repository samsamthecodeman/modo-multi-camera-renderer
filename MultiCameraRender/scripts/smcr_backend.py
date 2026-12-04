"""Modo renderer adapter shared by the native kit and headless worker."""
import os
import lx
try:
    import modo
except ImportError:
    import smcr_legacy_host as modo
from smcr_compat import text
from smcr_core import unique_names, validate_render_options


def quote(value):
    value = text(value)
    if any(c in value for c in '{}\r\n\x00'):
        raise ValueError('Command value contains unsupported characters.')
    return '{' + value + '}'


class ModoBackend(object):
    def __init__(self, output_format='', resolution=None):
        self.render_options = validate_render_options(output_format, resolution)
        self.scene = modo.Scene()
        self.render = self.scene.renderItem
        try:
            self.render.channel('playMult')
            self.has_multiplier = True
        except (LookupError, RuntimeError):
            self.has_multiplier = False
        self.outputs = [o for o in self.scene.items('renderOutput')
                        if o.channel('enable').get() and (getattr(modo, 'IS_LEGACY', False) or o.channel('render').get())]

    def channels(self):
        channels = [self.render.channel(name) for name in ('first', 'last', 'step', 'cameraIndex', 'outPat')]
        if self.render_options['resolution'] is not None:
            channels.extend(self.render.channel(name) for name in ('resX', 'resY'))
            if self.has_multiplier:
                channels.append(self.render.channel('playMult'))
        for output in self.outputs:
            channels.extend([output.channel('filename'), output.channel('format')])
        return channels

    def preflight(self, selected):
        if not self.outputs:
            raise ValueError('Enable at least one Render Output in the Shader Tree.')
        live = set(c.id for c in self.scene.cameras)
        if any(c['id'] not in live for c in selected):
            raise ValueError('A chosen camera no longer exists. Refresh Cameras and try again.')
        for channel in self.channels():
            if channel.isAnimated:
                raise ValueError('Remove animation from settings overridden by this batch before rendering.')
            # Driven channels cannot reliably be overridden for every frame.
            if channel.revCount:
                raise ValueError('A render setting is driven by a channel link. Disconnect it before batching.')

    def snapshot(self):
        return {'channels': [(c, c.get()) for c in self.channels()],
                'time': lx.eval('select.time ?')}

    def set_range(self, first, last, step):
        for name, number in (('first', first), ('last', last), ('step', step)):
            self.render.channel(name).set(number)
        # Ensure every frame has a unique filename even if the scene's custom
        # output pattern omits frame numbers. Each output has its own stem.
        self.render.channel('outPat').set('.[<LR>.]<FFFF>')

    def render_camera(self, identity, directory):
        # Use the command rather than scene.renderCamera's version-specific setter.
        if self.render_options['resolution'] is not None:
            width, height = self.render_options['resolution']
            self.render.channel('resX').set(width)
            self.render.channel('resY').set(height)
            if self.has_multiplier:
                self.render.channel('playMult').set('m100')
        lx.eval('render.camera ' + quote(identity))
        names = unique_names([{'id': output.id, 'name': output.name} for output in self.outputs], 'Output')
        for output in self.outputs:
            stem = names[output.id]
            output.channel('filename').set(os.path.join(directory, stem).replace('\\', '/'))
            if self.render_options['output_format']:
                output.channel('format').set(self.render_options['output_format'])
            elif not output.channel('format').get():
                output.channel('format').set('PNG')
        lx.out('Multi-Camera Render: ' + identity + ' -> ' + directory)
        lx.eval('!render.animation {*}')
        if not os.listdir(directory):
            raise RuntimeError('Modo did not save any files for this camera. Check Render Output visibility and formats.')

    def restore(self, snapshot):
        errors = []
        for channel, original in reversed(snapshot['channels']):
            try:
                channel.set(original)
            except Exception as error:
                errors.append(str(error))
        try:
            lx.eval('select.time ' + str(snapshot['time']))
        except Exception as error:
            errors.append(str(error))
        return errors
