"""Package the desktop launcher. Install PyInstaller into .build/packaging first."""
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root / '.build/packaging'))
import PyInstaller.__main__

PyInstaller.__main__.run([
    '--noconfirm', '--onefile', '--windowed', '--name', 'Multi-Camera Render',
    '--distpath', str(root / 'dist'), '--workpath', str(root / '.build/app'),
    '--specpath', str(root / '.build'),
    '--paths', str(root / 'standalone'),
    '--paths', str(root / 'MultiCameraRender/scripts'),
    '--add-data', str(root / 'standalone/headless_worker.py') + ';standalone',
    '--add-data', str(root / 'MultiCameraRender/scripts/smcr_core.py') + ';MultiCameraRender/scripts',
    '--add-data', str(root / 'MultiCameraRender/scripts/smcr_compat.py') + ';MultiCameraRender/scripts',
    '--add-data', str(root / 'MultiCameraRender/scripts/smcr_legacy_host.py') + ';MultiCameraRender/scripts',
    '--add-data', str(root / 'MultiCameraRender/scripts/smcr_backend.py') + ';MultiCameraRender/scripts',
    '--add-data', str(root / 'MultiCameraRender/scripts/smcr_email.py') + ';MultiCameraRender/scripts',
    '--add-data', str(root / 'MultiCameraRender/scripts/lxserv/smcr_plugin.py') + ';MultiCameraRender/scripts/lxserv',
    str(root / 'standalone/app.pyw'),
])
with ZipFile(root / 'dist/Multi-Camera Render-Desktop-1.6.0.zip', 'w', ZIP_DEFLATED) as archive:
    archive.write(root / 'dist/Multi-Camera Render.exe', 'Multi-Camera Render.exe')
    archive.write(root / 'HEADLESS.md', 'START HERE.md')
print('Created desktop EXE and portable ZIP.')
