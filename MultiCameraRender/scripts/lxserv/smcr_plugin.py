"""Register modern native commands; Modo 801 uses built-in script aliases."""
import os
import sys
import lx

_scripts = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _scripts not in sys.path:
    sys.path.insert(0, _scripts)

if sys.version_info[0] >= 3:
    from smcr_commands import *
