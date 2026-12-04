"""Small Python 2.7/3 helpers shared by Modo workers."""
import os
try:
    text_type = unicode
except NameError:
    text_type = str


def text(value):
    if isinstance(value, bytes):
        return value.decode('utf-8')
    return text_type(value)


def replace(source, target):
    if hasattr(os, 'replace'):
        os.replace(source, target)
    elif os.name == 'nt':
        import ctypes
        operation = ctypes.windll.kernel32.MoveFileExW
        operation.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint]
        operation.restype = ctypes.c_int
        if not operation(text(source), text(target), 9):
            raise ctypes.WinError()
    else:
        os.rename(source, target)
