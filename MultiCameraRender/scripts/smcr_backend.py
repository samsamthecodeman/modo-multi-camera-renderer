"""Modo renderer adapter shared by the native kit and headless worker."""
import os
import lx
import modo
from smcr_core import safe_name


def quote(value):
    value = str(value)
    if any(c in value for c in '{}\r\n\x00'):
        raise ValueError('Command value contains unsupported characters.')
    return '{' + value + '}'


class ModoBackend:
    def __init__(self):
        self.scene = modo.Scene()
        self.render = self.scene.renderItem
        self.outputs = [o for o in self.scene.items('renderOutput')
                        if o.channel('enable').get() and o.channel('render').get()]

    def channels(self):
        channels = [self.render.channel(name) for name in ('first', 'last', 'step', 'cameraIndex', 'outPat')]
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
                raise ValueError('Remove animation from the render range, render camera, and output path/format controls before batching.')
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
        lx.eval('render.camera ' + quote(identity))
        for output in self.outputs:
            stem = safe_name(output.name, output.id)
            output.channel('filename').set(os.path.join(directory, stem).replace('\\', '/'))
            if not output.channel('format').get():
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
