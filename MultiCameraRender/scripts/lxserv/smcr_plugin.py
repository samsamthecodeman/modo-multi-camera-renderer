"""Register native commands, or explain unsupported legacy Python hosts."""
import os
import sys
import lx
import lxu.command

_scripts = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _scripts not in sys.path:
    sys.path.insert(0, _scripts)

if sys.version_info[0] < 3:
    class UnsupportedModo(lxu.command.BasicCommand):
        def cmd_Flags(self):
            return lx.symbol.fCMD_UI

        def basic_Execute(self, msg, flags):
            message = ('Multi-Camera Render requires Modo with Python 3. '
                       'Modo 801 uses Python 2.7 and is not supported by this release. '
                       'Modo 17.1v1 on Windows is the tested version.')
            lx.out(message)
            if not lx.eval('query platformservice isheadless ?'):
                lx.eval('dialog.setup info')
                lx.eval('dialog.title {Multi-Camera Render - Compatibility}')
                lx.eval('dialog.msg {' + message + '}')
                lx.eval('dialog.open')

    lx.bless(UnsupportedModo, 'smcr.open')
else:
    from smcr_commands import *
