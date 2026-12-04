"""Real Modo format/resolution overrides and unchanged source-scene check."""
import hashlib
import struct
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent / 'standalone'))
from runner import HeadlessJob, discover_modo
from verify_headless import wait
root = Path(__file__).resolve().parent
scene = root / 'verification-headless/two cameras test.lxo'
before = hashlib.sha256(scene.read_bytes()).hexdigest()
info = wait(HeadlessJob(discover_modo(), scene))['scene_info']
for fmt, ext in [('PNG', 'png'), ('JPG', 'jpg')]:
    result = wait(HeadlessJob(discover_modo(), scene, 'render', first=1, last=1,
        cameras=[c['id'] for c in info['cameras']], output=str(root / 'verification-headless/overrides'),
        output_format=fmt, resolution=(32, 24)))
    images = list(Path(result['batch_dir']).rglob('*.' + ext))
    assert len(images) == 4, images
    for image in images:
        data = image.read_bytes()
        if ext == 'png':
            size = struct.unpack('>II', data[16:24])
        else:
            assert data[:2] == b'\xff\xd8'
            offset = 2
            while offset < len(data):
                assert data[offset] == 255
                marker = data[offset + 1]
                offset += 2
                length = int.from_bytes(data[offset:offset + 2], 'big')
                if marker in (0xC0, 0xC1, 0xC2):
                    height, width = struct.unpack('>HH', data[offset + 3:offset + 7])
                    size = (width, height)
                    break
                offset += length
            else:
                raise AssertionError('No JPEG frame header')
        assert size == (32, 24), (image, size)
    print(fmt + ': 4 images at 32 x 24')
assert hashlib.sha256(scene.read_bytes()).hexdigest() == before
print('Source scene unchanged')
