""" Palaute pictures: checked by content and re-saved (S3, S4).

A picture is decoded with OpenCV; what doesn't decode (a script named .jpg,
a polyglot, more than OPENCV_IO_MAX_IMAGE_PIXELS pixels) is refused. Only the
decoded pixels are written back, so metadata such as GPS location is gone.
Files get random names in FEEDBACK_IMG_SAVELOC, which is publicly served.
"""
import os
import uuid

import cv2
import numpy as np

from app import app
from app.thumbnails import make_thumbnail, thumb_name

MAX_SIDE = 2000
JPEG_QUALITY = 85


def _allowed_format(data: bytes) -> bool:
    """ JPEG, PNG or WebP by their opening bytes: no other OpenCV decoder
    (TIFF, JPEG 2000, HDR, PxM...) is reachable from the upload (S3). """
    return (data[:3] == b'\xff\xd8\xff'
            or data[:8] == b'\x89PNG\r\n\x1a\n'
            or (data[:4] == b'RIFF' and data[8:12] == b'WEBP'))


def store_feedback_image(data: bytes) -> str:
    """ Check, scale (at most MAX_SIDE px) and save a picture.

    Returns its URL (FEEDBACK_IMG_DIR + random name). Raises
    ValueError('Kuva ei kelpaa.') for anything that isn't a picture.
    """
    if not data or not _allowed_format(data):
        raise ValueError('Kuva ei kelpaa.')
    buffer = np.frombuffer(data, dtype=np.uint8)
    try:
        image = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
    except cv2.error as exp:  # e.g. over OPENCV_IO_MAX_IMAGE_PIXELS
        raise ValueError('Kuva ei kelpaa.') from exp
    if image is None:
        raise ValueError('Kuva ei kelpaa.')
    height, width = image.shape[:2]
    longest = max(height, width)
    if longest > MAX_SIDE:
        scale = MAX_SIDE / longest
        image = cv2.resize(
            image,
            (max(1, round(width * scale)), max(1, round(height * scale))),
            interpolation=cv2.INTER_AREA,
        )
    # keep PNG for screenshots (sharp text), JPEG for everything else
    is_png = data[:8] == b'\x89PNG\r\n\x1a\n'
    ext = '.png' if is_png else '.jpg'
    params = [] if is_png else [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY]
    ok, encoded = cv2.imencode(ext, image, params)
    if not ok:
        raise ValueError('Kuva ei kelpaa.')
    folder = app.config['FEEDBACK_IMG_SAVELOC']
    os.makedirs(folder, exist_ok=True)
    name = uuid.uuid4().hex + ext
    path = os.path.join(folder, name)
    with open(path, 'wb') as out:
        out.write(encoded.tobytes())
    make_thumbnail(path, os.path.join(folder, thumb_name(name)))
    return app.config['FEEDBACK_IMG_DIR'] + name


def delete_feedback_image(image_src: str) -> None:
    """ Remove a picture's file and thumbnail (missing files are fine). """
    name = image_src.rsplit('/', 1)[-1]
    if not name or name.startswith('.'):
        return
    folder = app.config['FEEDBACK_IMG_SAVELOC']
    for path in (os.path.join(folder, name),
                 os.path.join(folder, thumb_name(name))):
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
