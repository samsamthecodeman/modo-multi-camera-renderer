"""Multi-Camera Render: native Forms UI and built-in Modo renderer."""
import hashlib
import os
import sys

import lx
import lxifc
import lxu.command
import modo
import modo.dialogs

_scripts = os.path.dirname(os.path.abspath(__file__))
if _scripts not in sys.path:
    sys.path.insert(0, _scripts)
from smcr_core import run_batch, safe_name, validate

_busy = False
_scene = None
_camera_values = {}


def quote(value):
    value = str(value)
    if any(c in value for c in '{}\r\n\x00'):
        raise ValueError('Command value contains unsupported characters.')
    return '{' + value + '}'


def value(name, new=None):
    if new is None:
        return lx.eval('user.value smcr.' + name + ' ?')
    lx.eval('user.value smcr.' + name + ' ' + quote(new))


def define(name, kind, label, default, life='config'):
    full = 'smcr.' + name
    if not lx.eval('query scriptsysservice userValue.isDefined ? ' + full):
        lx.eval('user.defNew ' + full + ' ' + kind + ' ' + life)
        lx.eval('user.def ' + full + ' username ' + quote(label))
        value(name, default)


def initialize():
    define('first', 'integer', 'First Frame', 1)
    define('last', 'integer', 'Last Frame', 150)
    define('step', 'integer', 'Frame Step', 1)
    define('directory', 'string', 'Output Folder', os.path.expanduser('~/Desktop/Modo Renders').replace('\\', '/'))


def cameras():
    global _scene, _camera_values
    scene = modo.Scene()
    scene_identity = scene.sceneItem.id
    if _scene != scene_identity:
        _scene = scene_identity
        _camera_values = {}
    result = []
    for camera in sorted(scene.cameras, key=lambda cam: (cam.name.lower(), cam.id)):
        if camera.id not in _camera_values:
            key = 'camera_' + hashlib.sha256((scene_identity + camera.id).encode('utf-8')).hexdigest()[:24]
            _camera_values[camera.id] = key
            define(key, 'boolean', camera.name.replace('{', '(').replace('}', ')').replace('\n', ' ').replace('\r', ' '), 0, 'temporary')
        key = _camera_values[camera.id]
        # Renames retain selection and update the checkbox label.
        label = camera.name.replace('{', '(').replace('}', ')').replace('\n', ' ').replace('\r', ' ')
        lx.eval('user.def smcr.' + key + ' username ' + quote(label))
        result.append({'id': camera.id, 'name': camera.name, 'key': key})
    return result


def settings():
    initialize()
    selected = [dict(id=c['id'], name=c['name']) for c in cameras() if value(c['key'])]
    return int(value('first')), int(value('last')), int(value('step')), selected, str(value('directory'))


from smcr_backend import ModoBackend


class Action(lxu.command.BasicCommand):
    def cmd_Flags(self):
        return lx.symbol.fCMD_MODEL

    def basic_Enable(self, msg):
        return not _busy

    def basic_Execute(self, msg, flags):
        try:
            self.execute()
        except Exception as error:
            lx.out('Multi-Camera Render: ' + str(error))
            modo.dialogs.alert('Multi-Camera Render', str(error), dtype='error')
            msg.SetCode(lx.result.FAILED)


class Open(Action):
    def cmd_Flags(self):
        return lx.symbol.fCMD_UI

    def execute(self):
        initialize()
        cameras()
        lx.eval('attr.formPopover {smcr.main:sheet} pin:true')


class Refresh(Action):
    def cmd_Flags(self):
        return lx.symbol.fCMD_UI

    def execute(self):
        initialize()
        cameras()
        lx.eval('attr.formPopover {smcr.main:sheet} pin:true')


class SceneRange(Action):
    def execute(self):
        initialize()
        render = modo.Scene().renderItem
        for name in ('first', 'last', 'step'):
            value(name, render.channel(name).get())


class Choose(Action):
    def __init__(self):
        Action.__init__(self)
        self.dyna_Add('mode', lx.symbol.sTYPE_STRING)

    def execute(self):
        mode = self.dyna_String(0)
        if mode not in ('all', 'none', 'selected'):
            raise ValueError('Choose all, none, or selected.')
        selected = set(item.id for item in modo.Scene().selected)
        for camera in cameras():
            value(camera['key'], int(mode == 'all' or (mode == 'selected' and camera['id'] in selected)))


class Browse(Action):
    def execute(self):
        initialize()
        folder = modo.dialogs.dirBrowse('Multi-Camera Render - Output Folder', str(value('directory')))
        if folder:
            value('directory', folder.replace('\\', '/'))


class Summary(Action):
    def execute(self):
        first, last, step, selected, folder = settings()
        folder = validate(first, last, step, selected, folder)
        ModoBackend().preflight(selected)
        count = (last - first) // step + 1
        modo.dialogs.alert('Review Batch', '{0} cameras x {1} frames = {2} camera frames\nRange: {3} to {4}, step {5}\n\n{6}\n\nOutput: {7}\nA new batch folder will be created.\nEnabled render outputs retain their formats; unset formats use PNG.'.format(
            len(selected), count, len(selected) * count, first, last, step,
            '\n'.join(c['name'] for c in selected), folder))


class Render(Action):
    def execute(self):
        global _busy
        args = settings()
        _busy = True
        try:
            folder = run_batch(ModoBackend(), *args)
        finally:
            _busy = False
        modo.dialogs.alert('Multi-Camera Render', 'Batch complete.\n\n' + folder)


class CameraHints(lxifc.UIValueHints):
    def __init__(self, commands):
        self.commands = commands

    def uiv_Flags(self):
        return lx.symbol.fVALHINT_FORM_COMMAND_LIST

    def uiv_FormCommandListCount(self):
        return len(self.commands)

    def uiv_FormCommandListByIndex(self, index):
        return self.commands[index]


class CameraList(lxu.command.BasicCommand):
    def __init__(self):
        lxu.command.BasicCommand.__init__(self)
        self.dyna_Add('controls', lx.symbol.sTYPE_INTEGER)
        self.basic_SetFlags(0, lx.symbol.fCMDARG_QUERY)

    def arg_UIValueHints(self, index):
        entries = cameras()
        return CameraHints(['user.value smcr.' + c['key'] + ' ?' for c in entries] or ['- No cameras in this scene'])


for name, implementation in [('open', Open), ('refresh', Refresh), ('sceneRange', SceneRange),
                              ('choose', Choose), ('browse', Browse), ('summary', Summary),
                              ('render', Render), ('cameras', CameraList)]:
    lx.bless(implementation, 'smcr.' + name)
