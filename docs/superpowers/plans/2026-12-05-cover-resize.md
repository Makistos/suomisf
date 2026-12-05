# Cover Resize on the Server Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Uploaded edition and issue covers are resized on the server with
pixel-area averaging to exactly 500 px high, as sharp as Paint.NET.

**Architecture:** New `app/covers.py` with `resize_cover()`; both upload
handlers call it after saving and before the thumbnail. The frontend stops
resizing to 500 and only converts to JPEG / caps at 2000 px.

**Tech Stack:** Flask, OpenCV 4.14 (`opencv-python-headless`), pytest
(backend `~/src/suomisf`); React/TS, Vitest, Playwright (frontend
`~/src/suomisf-ui`).

**Spec:** `docs/superpowers/specs/2026-12-05-cover-resize-design.md`

## Global Constraints

- Cover height exactly 500 px; width `max(1, round(w * 500 / h))`.
- Shrink: `cv2.INTER_AREA`. Enlarge: `cv2.INTER_CUBIC`. Height == 500:
  file untouched, byte for byte.
- JPEG quality 95, `cv2.IMWRITE_JPEG_SAMPLING_FACTOR` =
  `cv2.IMWRITE_JPEG_SAMPLING_FACTOR_444`.
- Unreadable image: file removed, HTTP 400, message
  `Kuvaa ei voitu lukea`, no DB row, no change log.
- Frontend cap 2000 px high, JPEG quality 0.95; a JPEG ≤ 2000 px high is
  sent unchanged.
- Backend lines ≤ 79 chars (suomisf CLAUDE.md). Work on `master` in both
  repos. Never run tests against the main database.
- Deploy order: backend before or with the frontend.

## Review Focus

1. Phone JPEG with EXIF orientation 6 (portrait shot stored sideways):
   stored cover is upright, 500 px along the visual height.
2. Grayscale JPEG: stored as a 3-channel JPEG 500 px high, not refused.
3. Saving the resized file fails (e.g. disk error): upload answers 500,
   the file is removed, no DB row.
4. Existing roundtrip tests upload a tiny JPEG (`JPEG` in
   `tests/api/test_admin_roundtrips.py`): it is now enlarged to 500 px and
   those tests still pass.
5. A small JPEG (300 px) from the UI is not resized in the browser; the
   server enlarges it.

Tests for 1–3 are in Task 1/2; 4 is the full suite run in Task 2; 5 is in
Task 3.

---

### Task 1: `resize_cover()` in the backend

**Files:**
- Create: `app/covers.py`
- Create: `tests/fixtures/covers/vandermeer_700.jpg` (copy of
  `app/static/images/books/Vandermeer_Jeff_Kuningaskalmari_Tahtivaeltaja_2007_1.jpg`,
  a real 700 px cover)
- Test: `tests/test_covers.py`

**Interfaces:**
- Produces: `COVER_HEIGHT = 500`, `JPEG_QUALITY = 95`,
  `resize_cover(path: str, height: int = COVER_HEIGHT) -> bool` in
  `app/covers.py`. True = file is now a JPEG `height` px high (or was
  already). False = OpenCV could not read it; the file is left as it was.
  Raises `OSError` if the write fails.

- [ ] **Step 1: Write the failing tests** in `tests/test_covers.py` (all
  work on copies in `tmp_path`):
  - `test_tall_cover_shrinks_to_500`: fixture (700 px) →
    `cv2.imread(out).shape[:2] == (500, round(w * 500 / 700))`.
  - `test_matches_inter_area_reference`: mean absolute difference between
    the stored file and `cv2.resize(src, size, INTER_AREA)` < 2.0.
  - `test_small_cover_is_enlarged`: generated 300 px JPEG → height 500.
  - `test_500_px_jpeg_kept_byte_for_byte`: a 500 px JPEG written with
    quality 70 → file bytes identical after the call, returns True.
  - `test_written_with_444_sampling`: parse the SOF0 (`FFC0`) segment;
    every component's sampling byte is `0x11`.
  - `test_unreadable_returns_false_and_leaves_file`: `b'not an image'` →
    False, file bytes unchanged.
  - `test_exif_orientation_applied`: JPEG 400×200 (w×h) with an APP1 Exif
    segment, orientation 6, inserted after SOI by a test helper → stored
    shape `(500, 250)`.
  - `test_grayscale_jpeg`: `cv2.imwrite` of a 2-D array 700 high → stored
    3-channel, height 500.

- [ ] **Step 2: Run** `pdm run pytest tests/test_covers.py -v`
  Expected: FAIL, `ModuleNotFoundError: app.covers`.

- [ ] **Step 3: Implement `resize_cover`** in `app/covers.py`: read with
  `cv2.IMREAD_COLOR` (applies EXIF orientation), return False on None,
  return True without writing if height already matches, else resize and
  `cv2.imwrite` with the Global Constraints JPEG params; raise `OSError`
  if `imwrite` returns False. Module docstring: why (browser canvas
  resize was blurry, see spec).

- [ ] **Step 4: Run** `pdm run pytest tests/test_covers.py -v`
  Expected: 8 passed.

- [ ] **Step 5: Commit**
  `git add app/covers.py tests/test_covers.py tests/fixtures/covers`
  `git commit -m "Covers: resize_cover() with INTER_AREA, JPEG 95 4:4:4"`

### Task 2: Both upload endpoints resize

**Files:**
- Modify: `app/impl_editions.py` (`edition_image_upload`, ~line 866)
- Modify: `app/impl_issues.py` (`issue_image_add`, ~line 695)
- Test: `tests/api/test_cover_uploads.py` (new; reuse `_login`, the
  temporary cover folders from `conftest`, `EDITION_ID = 86` and the issue
  set-up pattern from `tests/api/test_admin_roundtrips.py`)
- Docs: `API_DOCUMENTATION.md` (both POST …/images entries),
  `tests/TEST_DOCUMENTATION.md`, wiki `../suomisf-ui.wiki/Ylläpito.md`
  lines ~256, ~563, ~748

**Interfaces:**
- Consumes: `resize_cover(path) -> bool` from Task 1.

- [ ] **Step 1: Write the failing tests**:
  - `test_edition_upload_is_500_high`: POST a 1000 px JPEG (fixture from
    Task 1 enlarged in the test with `cv2.resize`) to
    `/api/editions/86/images` → 200; stored file (from the returned
    `image_src`) height 500; thumbnail exists. Delete the image after.
  - `test_issue_upload_is_500_high`: same for `/api/issues/<id>/images`.
  - `test_unreadable_upload_refused` (both endpoints, parametrised):
    `b'not an image'` named `x.jpg` → 400, body contains
    `Kuvaa ei voitu lukea`, no new file in the folder, image list
    unchanged.
  - `test_write_failure_removes_file`: monkeypatch
    `app.impl_editions.resize_cover` to raise `OSError` → 500, no new
    file, no new image row.

- [ ] **Step 2: Run** `pdm run pytest tests/api/test_cover_uploads.py -v`
  Expected: FAIL (stored height 1000; unreadable accepted with 200).

- [ ] **Step 3: Call `resize_cover`** in both handlers right after
  `image.save(...)` and before `make_thumbnail_for`. False → `os.remove`
  the file, return `ResponseType('Kuvaa ei voitu lukea',
  HttpResponseCode.BAD_REQUEST.value)`. `OSError` → remove the file if
  present, log, return 500 `Tiedoston tallennus epäonnistui`.

- [ ] **Step 4: Run** the new tests, then the full suite (recreate the
  test DB and test user first, per CLAUDE.md): `pdm run pytest`
  Expected: all pass except the 2 known snapshot failures in
  `tests/api/test_entities.py`.

- [ ] **Step 5: Docs.** API docs: both endpoints "Stores the cover as a
  JPEG exactly 500 px high (pixel-area averaging when shrinking); 400
  `Kuvaa ei voitu lukea` if the file is not a readable image".
  TEST_DOCUMENTATION: Task 1 and 2 tests. Wiki: line ~256 → the server
  (not the browser) resizes to exactly 500 px; the browser only converts
  to JPEG and shrinks very large photos; keep the advice about small
  images; ~563 and ~748 stay true, check wording. Commit and push the
  wiki (allowed by suomisf CLAUDE.md).

- [ ] **Step 6: Commit and reload**
  `git commit -m "Cover uploads: resize to 500 px on the server"`;
  then `kill -HUP $(cat /tmp/gunicorn.pid)` and `curl -s -o /dev/null
  -w '%{http_code}' localhost:5000/api/frontpagedata` → 200.

### Task 3: Frontend stops resizing to 500

**Files:**
- Modify: `~/src/suomisf-ui/src/utils/prepare-cover-upload.ts`
- Test: `~/src/suomisf-ui/src/utils/prepare-cover-upload.test.ts`

**Interfaces:**
- Produces: `MAX_UPLOAD_HEIGHT = 2000`,
  `prepareCoverUpload(file: File): Promise<File>` (same signature),
  `capToHeight(width: number, height: number, max = MAX_UPLOAD_HEIGHT):
  { width: number; height: number }` (unchanged size if `height <= max`).
  `COVER_HEIGHT` and `fitToHeight` are removed (only this file and its
  test use them; check with grep).

- [ ] **Step 1: Update tests:**
  - `capToHeight(3000, 4000)` → `{ width: 1500, height: 2000 }`;
    `capToHeight(200, 300)` → `{ width: 200, height: 300 }`.
  - JPEG 330×300 → returned `toBe(f)` (not enlarged; Review Focus 5).
  - JPEG 1500×2000 → returned unchanged.
  - JPEG 3000×4000 → canvas 1500×2000, `toBlob` called with
    `'image/jpeg', 0.95`, name `.jpg`.
  - PNG 400×600 → converted, canvas 400×600, name `.jpg`.
  - Existing rename and HEIC-error tests kept.

- [ ] **Step 2: Run** `npx vitest run src/utils/prepare-cover-upload.test.ts`
  Expected: FAIL.

- [ ] **Step 3: Implement.** Pass-through condition: `isJpeg(file) &&
  bitmap.height <= MAX_UPLOAD_HEIGHT` (rename as now). Otherwise draw at
  `capToHeight(...)` on white, quality 0.95. Update the file's docstring:
  the server makes the 500 px cover; the browser only keeps uploads small
  and in JPEG.

- [ ] **Step 4: Run** the unit test, then `npm run lint`,
  `npx tsc --noEmit`, `npx vitest run`. Expected: all pass.

- [ ] **Step 5: Commit**
  `git commit -m "Cover uploads: server resizes; browser only caps at 2000 px"`

### Task 4: E2E cover upload

**Files:**
- Test: `~/src/suomisf-ui/tests/admin/cover-upload.spec.ts` (new; follow
  `tests/admin/feedback-admin.spec.ts` for `setInputFiles` and auth)
- Fixture: `~/src/suomisf-ui/tests/fixtures/cover-1200.png` (generate once
  from the Task 1 cover enlarged to 1200 px and saved as PNG)

**Interfaces:**
- Consumes: Task 2 backend (E2E backend on :5001 must run the new code)
  and Task 3 frontend.

- [ ] **Step 1: Write the test:** as admin, open the new work page of a
  work with one edition and no cover (or delete-after pattern), upload
  `cover-1200.png` through `cover-tools`; wait for the cover to appear;
  fetch its `src` with `request.get` and read the JPEG height from the
  SOF0 segment → 500. Delete the cover afterwards.

- [ ] **Step 2: Run** `npx playwright test tests/admin/cover-upload.spec.ts`
  Expected: PASS (it would show 1200 → capped 1200 before Task 2;
  confirm it fails against a backend without Task 2 if cheap, else skip
  and say so).

- [ ] **Step 3: Commit**
  `git commit -m "E2E: cover upload is stored 500 px high"`

## After the tasks

- Final whole-branch review; `/security-pipeline build .` in both repos
  (the owner types it); push only on the owner's yes; deploy backend
  first.
