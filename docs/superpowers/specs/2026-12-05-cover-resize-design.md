# Cover resize on the server (design, 2026-12-05)

Approved by the owner 2026-12-05.

## Why

Since 2026-11-07 (suomisf-ui `502fac1`) the browser resizes every uploaded
edition and issue cover to exactly 500 px high with one canvas
`drawImage` call. The result is blurry: in the owner's sample the same
source resized with Paint.NET was about 7x sharper (Laplacian variance
5974 vs 827). Covers must stay exactly 500 px high.

## Goals

- Uploaded covers as sharp as a Paint.NET resize of the same source.
- Every stored new cover exactly 500 px high, width in proportion,
  whatever client uploads it (UI or direct API call).
- Same result in every browser.

## Non-goals

- Re-processing covers already stored (originals are gone).
- Changing thumbnails (`app/thumbnails.py`, 320 px WebP).
- Changing the 500 px height.

## Anti-goals

- Phone photos that no longer upload (size limits, HEIC handled as now).
- Re-compressing a cover that is already right (generation loss).

## Approaches

- **A. Resize on the server (picked by the owner).** Browser only converts
  to JPEG and caps at 2000 px; backend makes the 500 px cover with OpenCV
  `INTER_AREA`. Deterministic, covers API uploads, testable in pytest.
  Costs changes in both repos and a backend-first deploy.
- B. `pica` (Lanczos) in the browser. Frontend only, but a new dependency,
  still browser-dependent, API uploads unchecked.
- C. Step-halving on the canvas. Tiny change, but still the browser's own
  filter; likely softer than Paint.NET.

## Design

### Backend (suomisf)

- New `resize_cover(path) -> bool` beside the thumbnail code. Called by
  `edition_image_upload` (`app/impl_editions.py`) and `issue_image_add`
  (`app/impl_issues.py`) after the file is saved and before
  `make_thumbnail_for`.
- Height > 500: `cv2.INTER_AREA` (pixel-area averaging, like Paint.NET's
  default downscale). Height < 500: `cv2.INTER_CUBIC` (bicubic, like
  Paint.NET's upscale). Width = round(width * 500 / height), at least 1.
- Height == 500: file left byte for byte as uploaded.
- Writes JPEG quality 95, chroma sampling 4:4:4
  (`IMWRITE_JPEG_SAMPLING_FACTOR`, OpenCV 4.14 supports it), overwriting
  the saved file. EXIF is dropped (incl. GPS) from resized files; a file
  already 500 px high keeps its bytes and so its EXIF, as before.
  Orientation is applied by `cv2.imread` before resizing.
- Unreadable image: file removed, upload refused with 400
  "Kuvaa ei voitu lukea", nothing written to the database.

### Frontend (suomisf-ui)

- `src/utils/prepare-cover-upload.ts`: no longer resizes to 500. A JPEG at
  most 2000 px high is sent unchanged (renamed to .jpg if needed). Other
  formats are converted to JPEG; anything taller than 2000 px is scaled to
  2000 px; JPEG quality 0.95. Uploads stay under 900 KB (production nginx
  takes 1 MB per request; found in the final review): a JPEG over it is
  re-encoded, stepping down 2000 px q0.95, q0.9, 1500 px q0.9, 1000 px
  q0.9, q0.8; the smallest is sent if none fits. HEIC message unchanged.

### Deploy order

Backend before (or with) the frontend: an old backend would store the new
frontend's up-to-2000 px images unresized.

## Tests

- Backend (real cover fixture in `tests/fixtures/`): tall cover saved
  exactly 500 px high with proportional width; small cover enlarged to
  500; 500 px JPEG kept byte for byte; unreadable file refused and
  removed; output pinned to an `INTER_AREA` reference of the same source
  (a one-step bilinear comparison was dropped: aliasing scores as
  "sharp"); JPEG written with 4:4:4 sampling; both upload endpoints call
  it.
- Frontend: unit tests of `prepareCoverUpload` updated; E2E cover upload.

## Docs

- `tests/TEST_DOCUMENTATION.md`, API docs for the two upload endpoints.
- Wiki `Ylläpito.md` if it describes cover size or handling.

## Left to the builder

- Module placement (`app/thumbnails.py` or a new `app/covers.py`).
- Exact fixture choice and sharpness threshold.
