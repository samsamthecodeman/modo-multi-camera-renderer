"""Build portable LPK/ZIP archives without caches or verification images."""
from pathlib import Path
import xml.etree.ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED
import shutil

root = Path(__file__).resolve().parent
kit = root / 'MultiCameraRender'
(kit / 'tools').mkdir(exist_ok=True)
shutil.copy2(root / 'dist/Multi-Camera Render.exe', kit / 'tools/Multi-Camera Render.exe')
files = sorted(p for p in kit.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc')
package = ET.Element('package', version='801')
node = ET.SubElement(package, 'kit', name='MultiCameraRender', restart='YES')
for file in files:
    relative = file.relative_to(root).as_posix()
    ET.SubElement(node, 'source', target=relative).text = relative
ET.SubElement(package, 'message', button='OK').text = 'Multi-Camera Render installed. Restart Modo, then choose Multi-Camera Render > Open Renderer from the menu bar.'
index = ET.tostring(package, encoding='utf-8', xml_declaration=True)
with ZipFile(root / 'MultiCameraRender-1.6.1.lpk', 'w', ZIP_DEFLATED) as archive:
    archive.writestr('index.xml', index)
    for file in files:
        archive.write(file, file.relative_to(root).as_posix())
with ZipFile(root / 'MultiCameraRender-1.6.1.zip', 'w', ZIP_DEFLATED) as archive:
    for file in files:
        archive.write(file, file.relative_to(root).as_posix())
    archive.write(root / 'README.md', 'README.md')
print('Packaged {0} kit files into LPK and ZIP.'.format(len(files)))
