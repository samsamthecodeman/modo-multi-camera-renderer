"""Subset of the modern modo API implemented using Modo 801's public lx SDK."""
import lx
import lxu.select
from smcr_compat import text
IS_LEGACY = True


def quote(value):
    value = text(value)
    if any(c in value for c in '{}\r\n\x00'):
        raise ValueError('Command value contains unsupported characters.')
    return '{' + value + '}'


class Channel(object):
    def __init__(self, item, name):
        self.item = item
        self.index = item.raw.ChannelLookup(name)

    def reader(self):
        return lx.object.ChannelRead(self.item.scene.raw.Channels(lx.symbol.s_ACTIONLAYER_EDIT,
                                                                lx.service.Selection().GetTime()))

    def get(self):
        reader = self.reader()
        kind = reader.Type(self.item.raw, self.index)
        if kind == lx.symbol.i_TYPE_INTEGER:
            return reader.Integer(self.item.raw, self.index)
        if kind == lx.symbol.i_TYPE_FLOAT:
            return reader.Double(self.item.raw, self.index)
        if kind == lx.symbol.i_TYPE_STRING:
            return reader.String(self.item.raw, self.index)
        raise ValueError('Unsupported render channel type.')

    def set(self, value):
        writer = lx.object.ChannelWrite(self.item.scene.raw.Channels(lx.symbol.s_ACTIONLAYER_EDIT,
                                                                    lx.service.Selection().GetTime()))
        kind = self.reader().Type(self.item.raw, self.index)
        if kind == lx.symbol.i_TYPE_INTEGER:
            if isinstance(value, (str, type(u''))):
                writer.EncodedInt(self.item.raw, self.index, value)
            else:
                writer.Integer(self.item.raw, self.index, int(value))
        elif kind == lx.symbol.i_TYPE_FLOAT:
            writer.Double(self.item.raw, self.index, float(value))
        elif kind == lx.symbol.i_TYPE_STRING:
            writer.String(self.item.raw, self.index, text(value))
        else:
            raise ValueError('Unsupported render channel type.')

    @property
    def isAnimated(self):
        return bool(self.reader().IsAnimated(self.item.raw, self.index))

    @property
    def revCount(self):
        graph = lx.object.ChannelGraph(self.item.scene.raw.GraphLookup(lx.symbol.sGRAPH_CHANLINKS))
        return graph.RevCount(self.item.raw, self.index)


class Item(object):
    def __init__(self, raw, scene):
        self.raw = lx.object.Item(raw)
        self.scene = scene
        self.id = self.raw.Ident()
        self.name = self.raw.Name() or self.raw.UniqueName()

    def channel(self, name):
        return Channel(self, name)


class Scene(object):
    def __init__(self):
        self.raw = lxu.select.SceneSelection().current()

    def items(self, name):
        kind = lx.service.Scene().ItemTypeLookup(name)
        return [Item(self.raw.ItemByIndex(kind, i), self) for i in range(self.raw.ItemCount(kind))]

    @property
    def renderItem(self):
        return self.items('render')[0]

    @property
    def cameras(self):
        return self.items('camera')

    @property
    def selected(self):
        return [Item(item, self) for item in lxu.select.ItemSelection().current()]

    @property
    def sceneItem(self):
        return self.items('scene')[0]

    def Filename(self):
        return self.raw.Filename()


class Dialogs(object):
    @staticmethod
    def alert(title, message, dtype='info'):
        lx.eval('dialog.setup ' + ('error' if dtype == 'error' else 'info'))
        lx.eval('dialog.title ' + quote(title))
        lx.eval('dialog.msg ' + quote(message.replace('{', '(').replace('}', ')')))
        lx.eval('dialog.open')

    @staticmethod
    def dirBrowse(title, initial):
        lx.eval('dialog.setup dir')
        lx.eval('dialog.title ' + quote(title))
        lx.eval('dialog.result ' + quote(initial))
        try:
            lx.eval('dialog.open')
            return lx.eval('dialog.result ?')
        except RuntimeError:
            return None


dialogs = Dialogs()
