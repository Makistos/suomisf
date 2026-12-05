"""
Cover resizing on upload (app/covers.py).

The fixture is a real 700 px cover from the site. Every test works on
copies in tmp_path.
"""
import os
import shutil
import struct

import cv2
import numpy as np

from app.covers import COVER_HEIGHT, resize_cover

FIXTURE = os.path.join(os.path.dirname(__file__), 'fixtures', 'covers',
                       'vandermeer_700.jpg')


def _copy_fixture(tmp_path):
    path = str(tmp_path / 'cover.jpg')
    shutil.copy(FIXTURE, path)
    return path


def _write(tmp_path, image, quality=95, name='gen.jpg'):
    path = str(tmp_path / name)
    cv2.imwrite(path, image, [cv2.IMWRITE_JPEG_QUALITY, quality])
    return path


def _noise(height, width):
    rng = np.random.default_rng(1)
    return rng.integers(0, 256, (height, width, 3), dtype=np.uint8)


def _sampling_factors(path):
    """Sampling byte of each component in the JPEG's SOF0 segment."""
    data = open(path, 'rb').read()
    pos = 2
    while pos < len(data):
        marker, length = data[pos + 1], struct.unpack(
            '>H', data[pos + 2:pos + 4])[0]
        if marker == 0xC0:
            count = data[pos + 9]
            return [data[pos + 10 + 3 * i + 1] for i in range(count)]
        pos += 2 + length
    raise AssertionError('no SOF0 segment')


def _with_orientation(jpeg: bytes, orientation: int) -> bytes:
    """The JPEG with an Exif APP1 segment holding only Orientation."""
    tiff = (b'II*\x00' + struct.pack('<I', 8) + struct.pack('<H', 1)
            + struct.pack('<HHIHH', 0x0112, 3, 1, orientation, 0)
            + struct.pack('<I', 0))
    body = b'Exif\x00\x00' + tiff
    app1 = b'\xff\xe1' + struct.pack('>H', len(body) + 2) + body
    return jpeg[:2] + app1 + jpeg[2:]


def test_tall_cover_shrinks_to_500(tmp_path):
    path = _copy_fixture(tmp_path)
    height, width = cv2.imread(path).shape[:2]
    assert height == 700
    assert resize_cover(path)
    assert cv2.imread(path).shape[:2] == (
        COVER_HEIGHT, round(width * COVER_HEIGHT / height))


def test_matches_inter_area_reference(tmp_path):
    path = _copy_fixture(tmp_path)
    source = cv2.imread(path)
    height, width = source.shape[:2]
    size = (round(width * COVER_HEIGHT / height), COVER_HEIGHT)
    reference = cv2.resize(source, size, interpolation=cv2.INTER_AREA)
    assert resize_cover(path)
    diff = np.abs(cv2.imread(path).astype(float) - reference.astype(float))
    assert diff.mean() < 2.0


def test_small_cover_is_enlarged(tmp_path):
    path = _write(tmp_path, _noise(300, 200))
    assert resize_cover(path)
    assert cv2.imread(path).shape[:2] == (COVER_HEIGHT, 333)


def test_500_px_jpeg_kept_byte_for_byte(tmp_path):
    path = _write(tmp_path, _noise(COVER_HEIGHT, 330), quality=70)
    before = open(path, 'rb').read()
    assert resize_cover(path)
    assert open(path, 'rb').read() == before


def test_written_with_444_sampling(tmp_path):
    path = _copy_fixture(tmp_path)
    assert resize_cover(path)
    assert _sampling_factors(path) == [0x11, 0x11, 0x11]


def test_unreadable_returns_false_and_leaves_file(tmp_path):
    path = str(tmp_path / 'x.jpg')
    with open(path, 'wb') as f:
        f.write(b'not an image')
    assert resize_cover(path) is False
    assert open(path, 'rb').read() == b'not an image'


def test_exif_orientation_applied(tmp_path):
    """A phone photo stored sideways (orientation 6) ends up upright:
    stored 400 wide x 200 high, shown 200 wide x 400 high."""
    ok, encoded = cv2.imencode('.jpg', _noise(200, 400))
    assert ok
    path = str(tmp_path / 'phone.jpg')
    with open(path, 'wb') as f:
        f.write(_with_orientation(encoded.tobytes(), 6))
    assert resize_cover(path)
    assert cv2.imread(path).shape[:2] == (COVER_HEIGHT, 250)


def test_grayscale_jpeg(tmp_path):
    gray = _noise(700, 400)[:, :, 0]
    path = _write(tmp_path, gray)
    assert resize_cover(path)
    image = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    assert image.shape == (COVER_HEIGHT, 286, 3)
