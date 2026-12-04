"""Generate an 801 Forms palette without Python server interfaces."""
import os
import tempfile
import uuid
import xml.etree.ElementTree as ET
import lx
import smcr_commands as commands

_window = None


def legacy_controls(root):
    for control in root.iter('list'):
        value = control.get('val', '')
        if value.startswith('cmd smcr.'):
            action = value[len('cmd smcr.'):]
            control.set('val', 'cmd @smcr.legacy ' + action)


def open_panel(show=True):
    global _window
    entries = commands.cameras()
    source = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ui.cfg')
    original = ET.parse(source).getroot()
    config = ET.Element('configuration')
    frame = original.find("atom[@type='Frame']")
    config.append(frame)
    attributes = ET.SubElement(config, 'atom', type='Attributes')
    main = original.find(".//hash[@type='Sheet'][@key='smcr.main:sheet']")
    attributes.append(main)
    for index, child in enumerate(list(main)):
        if child.get('val') == 'cmd smcr.cameras ?':
            main.remove(child)
            for offset, camera in enumerate(entries):
                control = ET.Element('list', type='Control', val='cmd user.value smcr.' + camera['key'] + ' ?')
                main.insert(index + offset, control)
            break
    legacy_controls(config)
    identity = 'smcr801_' + uuid.uuid4().hex
    content = ET.tostring(config, encoding='utf-8')
    for old, new in [('smcr.window', identity + '.window'), ('smcr.layout', identity + '.layout'),
                     ('smcr.viewport.v111', identity + '.viewport'), ('smcr.main:sheet', identity + ':sheet')]:
        content = content.replace(old.encode('ascii'), new.encode('ascii'))
    handle, path = tempfile.mkstemp(prefix='smcr801_', suffix='.cfg')
    os.close(handle)
    try:
        with open(path, 'wb') as stream:
            stream.write(content)
        lx.eval('!config.import ' + commands.quote(path))
    finally:
        os.unlink(path)
    if _window:
        try:
            lx.eval('!layout.createOrClose cookie:' + commands.quote(_window) + ' open:false')
        except RuntimeError:
            pass
    _window = identity + '.window'
    if show:
        lx.eval('!layout.createOrClose cookie:' + commands.quote(_window) +
                ' layout:' + commands.quote(identity + '.layout') +
                ' open:true title:{Multi-Camera Render} width:420 height:820 persistent:false style:palette')
    return content
