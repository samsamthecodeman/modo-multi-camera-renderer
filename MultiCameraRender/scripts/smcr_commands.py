"""Multi-Camera Render: native Forms UI and built-in Modo renderer."""
import hashlib
import os
import sys
import subprocess
import time

import lx
if sys.version_info[0] >= 3:
    import lxifc
    import lxu.command
    CommandBase = lxu.command.BasicCommand
    HintsBase = lxifc.UIValueHints
else:
    class CommandBase(object):
        def __init__(self):
            self.arguments = []
        def dyna_Add(self, *args):
            pass
        def dyna_String(self, index):
            return self.arguments[index]
        def basic_SetFlags(self, *args):
            pass
    HintsBase = object
try:
    import modo
    import modo.dialogs
except ImportError:
    import smcr_legacy_host as modo

_scripts = os.path.dirname(os.path.abspath(__file__))
if _scripts not in sys.path:
    sys.path.insert(0, _scripts)
from smcr_core import run_batch, readable_name, validate, validate_render_options
from smcr_compat import text
if sys.version_info[0] < 3:
    import smcr_legacy_email as smcr_email
    import smcr_legacy_updates as smcr_updates
else:
    import smcr_email
    import smcr_updates
clock = getattr(time, "monotonic", time.time)
_updates_checked = False

_busy = False
_scene = None
_camera_values = {}
_native_mail = None


def quote(value):
    value = text(value)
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
    define('imageFormat', 'integer', 'Image Format', 0)
    lx.eval('user.def smcr.imageFormat list {scene;png;jpg}')
    lx.eval('user.def smcr.imageFormat listnames {Use scene settings;PNG;JPG (JPEG)}')
    define('overrideResolution', 'boolean', 'Override Resolution', 0)
    render = modo.Scene().renderItem
    define('width', 'integer', 'Width (pixels)', int(render.channel('resX').get()))
    define('height', 'integer', 'Height (pixels)', int(render.channel('resY').get()))
    scene_file = modo.Scene().Filename() or 'Untitled'
    define('sceneName', 'string', 'Scene Name', os.path.splitext(os.path.basename(scene_file))[0])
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
    return int(value('first')), int(value('last')), int(value('step')), selected, text(value('directory'))


def render_options():
    initialize()
    selected = str(value('imageFormat'))
    formats = {'scene': '', 'png': 'PNG', 'jpg': 'JPG', '0': '', '1': 'PNG', '2': 'JPG'}
    resolution = (int(value('width')), int(value('height'))) if value('overrideResolution') else None
    return validate_render_options(formats.get(selected, selected), resolution)


from smcr_backend import ModoBackend


class Action(CommandBase):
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
        if sys.version_info[0] < 3:
            import smcr_legacy_ui
            smcr_legacy_ui.open_panel()
        else:
            lx.eval('attr.formPopover {smcr.main:sheet} pin:true')
        global _updates_checked
        if not _updates_checked and smcr_updates.startup_enabled():
            try:
                launch_helper('--updates-startup-native', smcr_updates.VERSION)
                _updates_checked = True
            except Exception as error:
                lx.out('Update check could not start: ' + str(error))


class Refresh(Action):
    def cmd_Flags(self):
        return lx.symbol.fCMD_UI

    def execute(self):
        initialize()
        cameras()
        if sys.version_info[0] < 3:
            import smcr_legacy_ui
            smcr_legacy_ui.open_panel()
        else:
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
        folder = modo.dialogs.dirBrowse('Multi-Camera Render - Output Folder', text(value('directory')))
        if folder:
            value('directory', folder.replace('\\', '/'))


class Summary(Action):
    def execute(self):
        first, last, step, selected, folder = settings()
        folder = os.path.join(validate(first, last, step, selected, folder), readable_name(value('sceneName')))
        options = render_options()
        ModoBackend(**options).preflight(selected)
        format_text = options['output_format'] or 'Use scene formats (unset outputs use PNG)'
        resolution_text = ('{0} x {1} pixels at 100%'.format(*options['resolution'])
                           if options['resolution'] else 'Use scene resolution')
        count = (last - first) // step + 1
        modo.dialogs.alert('Review Batch', '{0} cameras x {1} frames = {2} camera frames\nRange: {3} to {4}, step {5}\n\n{6}\n\nOutput: {7}\nAn existing folder gets a numeric suffix, such as _02.\nRender settings: {8}'.format(
            len(selected), count, len(selected) * count, first, last, step,
            '\n'.join(c['name'] for c in selected), folder, format_text + '\nResolution: ' + resolution_text))


class Render(Action):
    def execute(self):
        global _busy, _native_mail
        args = settings()
        first, last, step, selected, output = args
        mail_settings = smcr_email.load_settings()
        password = ''
        if mail_settings['enabled']:
            password = smcr_email.password_from_settings(mail_settings)
            mail_settings = smcr_email.validate_settings(mail_settings, password)
        context = {'scene': modo.Scene().Filename() or 'Unsaved scene', 'first': first,
                   'last': last, 'step': step, 'cameras': selected, 'output': output}
        total = ((last - first) // step + 1) * len(selected) if step > 0 else 0
        started = clock()
        result = {'state': 'failed', 'total': total, 'completed': 'Unknown (see output folder)'}

        def progress(event):
            result['batch_dir'] = event['batch_dir']

        _busy = True
        try:
            folder = run_batch(ModoBackend(**render_options()), *args, progress=progress, scene_name=text(value('sceneName')))
            result.update(state='complete', batch_dir=folder, completed=total)
        except Exception as error:
            result['error'] = str(error)
            raise
        finally:
            _busy = False
            context['elapsed'] = '{0:.1f} seconds'.format(clock() - started)
            if smcr_email.notification_needed(mail_settings, result):
                try:
                    _native_mail = smcr_email.EmailTask(mail_settings, password, context, dict(result))
                except Exception as error:
                    _native_mail = {'state': 'failed', 'error': smcr_email.safe_error(error, password)}
                    lx.out('Render email failed: ' + _native_mail['error'])
        modo.dialogs.alert('Multi-Camera Render', 'Batch complete.\n\n' + folder)


def launch_helper(*arguments):
    kit = os.path.dirname(_scripts)
    candidates = [os.path.join(kit, 'tools', 'Multi-Camera Render.exe'),
                  os.path.join(os.path.dirname(kit), 'dist', 'Multi-Camera Render.exe')]
    executable = next((p for p in candidates if os.path.isfile(p)), None)
    if not executable:
        raise RuntimeError('Install the complete kit to use this settings window, or open it in the standalone app.')
    with open(os.devnull, 'wb') as sink:
        subprocess.Popen([executable] + list(arguments), stdin=sink, stdout=sink, stderr=sink,
                         creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))


class EmailSettings(Action):
    def cmd_Flags(self):
        return lx.symbol.fCMD_UI

    def execute(self):
        launch_helper('--email-settings-native')


class Updates(Action):
    def cmd_Flags(self):
        return lx.symbol.fCMD_UI

    def execute(self):
        launch_helper('--updates-native', smcr_updates.VERSION)


class EmailStatus(Action):
    def cmd_Flags(self):
        return lx.symbol.fCMD_UI

    def execute(self):
        if _native_mail is None:
            config = smcr_email.load_settings()
            text = 'Email notifications are ' + ('enabled.' if config['enabled'] else 'disabled.')
            text += '\nNo render email has been queued in this Modo session.'
        else:
            result = _native_mail.poll() if hasattr(_native_mail, 'poll') else _native_mail
            text = 'Render email: ' + result['state']
            if result.get('recipient'):
                text += '\nRecipient: ' + result['recipient']
            if result.get('error'):
                text += '\n' + result['error']
            if result['state'] == 'sent':
                text += '\nAccepted by the mail server; inbox delivery may still take time.'
        modo.dialogs.alert('Email Status', text)


class CameraHints(HintsBase):
    def __init__(self, commands):
        self.commands = commands

    def uiv_Flags(self):
        return lx.symbol.fVALHINT_FORM_COMMAND_LIST

    def uiv_FormCommandListCount(self):
        return len(self.commands)

    def uiv_FormCommandListByIndex(self, index):
        return self.commands[index]


class CameraList(CommandBase):
    def __init__(self):
        CommandBase.__init__(self)
        self.dyna_Add('controls', lx.symbol.sTYPE_INTEGER)
        self.basic_SetFlags(0, lx.symbol.fCMDARG_QUERY)

    def arg_UIValueHints(self, index):
        entries = cameras()
        return CameraHints(['user.value smcr.' + c['key'] + ' ?' for c in entries] or ['- No cameras in this scene'])


for name, implementation in [('open', Open), ('refresh', Refresh), ('sceneRange', SceneRange),
                              ('choose', Choose), ('browse', Browse), ('summary', Summary),
                              ('render', Render), ('cameras', CameraList),
                              ('emailSettings', EmailSettings), ('emailStatus', EmailStatus), ('updates', Updates)]:
    if sys.version_info[0] >= 3:
        lx.bless(implementation, 'smcr.' + name)
