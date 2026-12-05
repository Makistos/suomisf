"""
Resizing of uploaded book and magazine covers.

Every stored cover is exactly COVER_HEIGHT px high. The browser used to do
this with one canvas drawImage call, which gave blurry covers; here
shrinking uses pixel-area averaging (like Paint.NET's default resize), so
the result is sharp and the same whatever client uploads the file.
Design: docs/superpowers/specs/2026-12-05-cover-resize-design.md.
"""
import cv2

COVER_HEIGHT = 500
JPEG_QUALITY = 95

# 4:4:4: chroma subsampling visibly softens coloured lettering at 500 px.
_JPEG_PARAMS = [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY,
                cv2.IMWRITE_JPEG_SAMPLING_FACTOR,
                cv2.IMWRITE_JPEG_SAMPLING_FACTOR_444]


def resize_cover(path: str, height: int = COVER_HEIGHT) -> bool:
    """Overwrite the image at `path` with a JPEG exactly `height` px high.

    Returns False, leaving the file as it is, if it isn't a readable
    image. A file already `height` px high is left byte for byte, so it
    isn't compressed again. Raises OSError if writing fails.
    """
    # IMREAD_COLOR applies the EXIF orientation of phone photos and turns
    # grayscale into three channels.
    image = cv2.imread(path, cv2.IMREAD_COLOR)
    if image is None:
        return False
    original_height, original_width = image.shape[:2]
    if original_height == height:
        return True
    width = max(1, round(original_width * height / original_height))
    interpolation = (cv2.INTER_AREA if original_height > height
                     else cv2.INTER_CUBIC)
    resized = cv2.resize(image, (width, height), interpolation=interpolation)
    # Encode explicitly: imwrite would pick the format from the name.
    ok, encoded = cv2.imencode('.jpg', resized, _JPEG_PARAMS)
    if not ok:
        raise OSError(f'Could not encode {path} as JPEG')
    with open(path, 'wb') as out:
        out.write(encoded.tobytes())
    return True
