# Open Admin Registration with ID + Face Match Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Anyone can register on the admin host by giving an email and password, uploading an ID photo, and doing a live face scan that must match the ID face. Every registered account is a full admin.

**Architecture:** The Node face service gains `/extract-id`, which returns the descriptor of the largest face. Flask's new `POST /api/register` extracts the ID face and the live face, compares them in Python (euclidean distance ≤ 0.6, the same threshold as login), then creates the admin with the live face as its template and the ID image Fernet-encrypted. A new `/register` page, built on the existing `data-flow` camera JS, collects everything. The `FIP_ALLOW_SETUP` switch is removed.

**Tech Stack:** Flask, SQLAlchemy/Alembic (PostgreSQL), Jinja, vanilla JS, Node `@vladmandic/face-api`, unittest.

**Spec:** `docs/superpowers/specs/2026-11-29-open-registration-id-face-design.md`

## Global Constraints

- Every registration route answers only on the admin host (`admin_host_only` / `admin_page_host`).
- Password ≥ 8 chars and valid email (reuse `read_account` in `controllers/auth.py`).
- Match threshold `0.6` (same as `FACE_MATCH_THRESHOLD` in `face_service.cjs`).
- When any check fails, nothing is written.
- Login (password → face) and "Add admin" stay unchanged.
- Run tests with `python -m unittest discover -s tests` (needs `TEST_DATABASE_URL`).

## Review Focus

- ID photo with two faces (ghost photo): the largest face is used, with no error. Covered by Node logic in Task 1; checked by hand with `node --check` plus the manual run in Task 3.
- Email registered by someone else while the face service runs: the request returns 409 and nothing is saved (IntegrityError path). Test in Task 2.
- A large phone photo of the ID: the browser downscales it to ≤ 1280px JPEG so the request fits. `MAX_CONTENT_LENGTH` is raised to 2_000_000. Test in Task 2 that a ~1.2 MB JSON body isn't refused with 413.
- Missing `idImage`: returns 400 with the ID wording, and the face service is never called for the live face. Test in Task 2.
- Registering while already signed in: the `/register` page redirects to `/`. Test in Task 3.

---

### Task 1: Storage and face helpers for the ID

**Files:**
- Modify: `fipconnect/models/admin.py` (add columns)
- Create: `migrations/versions/0004_admin_id_document.py`
- Modify: `fipconnect/services/face.py`
- Modify: `face_service.cjs`
- Test: `tests/test_registration.py` (new; unit section)

**Interfaces:**
- Produces:
  - `Admin.id_document: Text | None` (Fernet token string), `Admin.id_uploaded_at: DateTime(tz) | None`
  - `face.extract_id_face_embedding(encoded_image, service_url, token) -> list[float]` (128 values). Calls service op `"extract-id"`. Validates the image with `validate_face_image` and the 128-finite-number shape like `extract_face_embedding` (factor the shared check into `_valid_embedding(value) -> bool`).
  - `face.faces_match(a: list[float], b: list[float]) -> bool`: euclidean distance ≤ `face.FACE_MATCH_THRESHOLD = 0.6`.
  - `face.encrypt_id_document(secret_key, encoded_image: str) -> str` and `face.decrypt_id_document(secret_key, token: str) -> str`. The cipher uses HKDF with the same salt as `face_cipher` but `info=b"admin id document"`.

- [ ] **Step 1: Write failing unit tests** in `tests/test_registration.py`, class `IdFaceHelperTests(unittest.TestCase)`:
  - `test_faces_match_threshold`: `faces_match([0.0]*128, [0.0]*128)` is True. `faces_match([0.0]*128, [0.05]*128)` is True (distance ≈ 0.566). `faces_match([0.0]*128, [0.06]*128)` is False (≈ 0.679).
  - `test_id_document_round_trip`: `decrypt_id_document("k", encrypt_id_document("k", "ZmFrZQ=="))` returns `"ZmFrZQ=="`. The token differs from `encrypt_face_embedding("k", ...)` output, so the key is not shared: decrypting an ID token with `face_cipher("k")` raises `InvalidToken`.
  - `test_extract_id_uses_id_operation`: patch `face.call_face_service` to return `{"embedding": [0.1]*128}` and patch `face.validate_face_image`. The call must use op `"extract-id"` and the result must equal `[0.1]*128`. A returned `{"embedding": [1]*5}` raises `RuntimeError`.
- [ ] **Step 2: Run** `python -m unittest tests.test_registration -v`. Expected: FAIL (AttributeError, functions missing).
- [ ] **Step 3: Implement** the face.py functions above.
- [ ] **Step 4: Add the Node endpoint.** In `face_service.cjs`, add `/extract-id` to the allowed POST URLs. It runs `extractIdEmbedding(image)`: detect all faces, throw a 400 `"No face found on the ID. Upload a clearer, well-lit photo of the ID."` if there are none, otherwise take the face with the largest `detection.box.area`, and return `{embedding}`. Branch before the existing `extractEmbedding` call so `/extract-id` doesn't run the one-face check. Then run `node --check face_service.cjs`. Expected: no output.
- [ ] **Step 5: Add the columns and migration.** Add both columns to `Admin`. Write the `0004` migration (`revision='0004'`, `down_revision='0003'`) with `op.add_column('admins', sa.Column('id_document', sa.Text(), nullable=True))` and `id_uploaded_at` as `sa.DateTime(timezone=True)`; the downgrade drops both.
- [ ] **Step 6: Run** `python -m unittest tests.test_registration tests.test_migrations -v`. Expected: PASS (`test_migration_matches_models` shows no diff).
- [ ] **Step 7: Commit:** `git commit -m "Store an encrypted ID per admin; face service reads the largest face on an ID"`

### Task 2: `POST /api/register`

**Files:**
- Modify: `fipconnect/controllers/auth.py`
- Modify: `fipconnect/services/accounts.py` (`new_admin` gains `id_image=None`)
- Modify: `fipconnect/config.py` (`MAX_CONTENT_LENGTH` → `2_000_000`)
- Test: `tests/test_registration.py` (class `RegisterApiTests(DatabaseTestCase)`)

**Interfaces:**
- Consumes: Task 1 helpers.
- Produces: `POST /api/register` with JSON `{email, password, idImage, faceImage}` and `X-CSRF-Token`. It returns `200 {"ok": true, "csrfToken": ...}` with the user signed in, or `{error}` with 400/409/503.
- `new_admin(email, password, embedding, id_image=None)`: when `id_image` is given, set `id_document=face.encrypt_id_document(...)` and `id_uploaded_at=now(UTC)`.

Order inside the route: CSRF → `read_account` (400 `INVALID_ACCOUNT`) → `idImage` must be a non-empty str (400 `"Upload a photo of your valid ID."`) → `email_taken` (409 `"An account with this email already exists."`) → `db.session.rollback()` → ID embedding (ValueError → 400; prefix the message with `"ID photo: "` unless it already mentions "ID") → live embedding via the existing `extract_embedding` helper → `faces_match` false → 400 `"Your face doesn't match the photo on the ID. Try again in good light, or upload a clearer ID."` → `email_taken` again → add + commit (IntegrityError → rollback, 409) → `sign_in(admin)`.

- [ ] **Step 1: Write failing tests.** Use the admin-host helpers like `tests/test_admin_auth_pages.py`, get CSRF from `/api/admin/bootstrap`, and patch `face.extract_id_face_embedding` / `face.extract_face_embedding`:
  - `test_register_creates_signed_in_admin_with_encrypted_id`: ID `[0.1]*128`, live `[0.1]*128` → 200. `GET /` on admin is 200 (signed in, not redirected). The DB row's `face_embedding` decrypts to the live embedding, `decrypt_id_document(app.secret_key, row.id_document) == idImage`, and `id_uploaded_at` is set.
  - `test_register_works_when_admins_already_exist`: create one admin first, then a second registration → 200; the admin count is 2.
  - `test_face_not_matching_id_is_refused`: ID `[0.0]*128`, live `[0.1]*128` → 400 with "doesn't match", and the admin count is unchanged.
  - `test_missing_id_is_refused_before_face_service`: no `idImage` → 400 "valid ID", and neither patched extractor is called.
  - `test_no_face_on_id_is_refused`: ID extractor raises `ValueError("No face found on the ID. ...")` → 400, the message is passed through, and there are 0 admins.
  - `test_duplicate_email_409`: same email twice → the second request gets 409.
  - `test_duplicate_during_scan_409`: patch `db.session.commit` to raise `IntegrityError` once → 409, and nothing is signed in.
  - `test_bad_csrf_refused` → 403 (whatever `require_csrf` returns), and nothing is saved.
  - `test_large_body_not_413`: an `idImage` of `"A" * 1_200_000` (with the extractors patched) does not return 413.
  - `test_register_client_host_404`: a POST on the client host (`http://localhost`) returns 404.
- [ ] **Step 2: Run** `python -m unittest tests.test_registration -v`. Expected: the new tests FAIL with 404 / 413.
- [ ] **Step 3: Implement** the route (decorated `@bp.post("/api/register")` and `@admin_host_only`), the `new_admin` param, and the config change.
- [ ] **Step 4: Run** `python -m unittest discover -s tests`. Expected: all PASS.
- [ ] **Step 5: Commit:** `git commit -m "Open admin registration: ID face must match the live scan"`

### Task 3: Register page, remove the setup switch, docs

**Files:**
- Create: `templates/admin/register.html`
- Modify: `fipconnect/controllers/admin_pages.py` (`/register`, `/setup`, `/login`)
- Modify: `templates/admin/login.html` (link)
- Modify: `admin_static/admin.js` (flow `signup`, ID file read + downscale)
- Modify: `fipconnect/controllers/auth.py` (drop the `ALLOW_SETUP` check in `setup_admin` and `setupAllowed` in bootstrap)
- Modify: `fipconnect/config.py` (drop `ALLOW_SETUP`)
- Delete: `templates/admin/setup_off.html`, `templates/admin/setup.html`
- Modify: `.env.example`, `README.md`
- Test: `tests/test_registration.py` (class `RegisterPageTests`), `tests/test_admin_auth_pages.py`, `tests/test_app.py`

**Interfaces:**
- Consumes: `POST /api/register` (Task 2).
- `GET /register`: redirects to `/` (303) if signed in; otherwise renders `admin/register.html`.
- `GET /setup` → 303 to `/register`. `GET /login` with 0 admins → 303 to `/register` (was `/setup`).
- The page has `<form data-flow="signup" data-next="/">` with `account_fields("register")` plus `<input type="file" name="id_image" accept="image/jpeg,image/png" required>`, labelled "Valid ID (photo with your face)", followed by `{% include "partials/face_camera.html" %}`. The copy says the face scan must match the ID photo.
- `admin.js`: `endpoints.signup = "/api/register"`. In `begin()`, when the form has `input[name=id_image]`, load the file into an `Image`, draw it onto a canvas scaled so its longest side is ≤ 1280, `toBlob("image/jpeg", 0.85)`, and set `account.idImage` to the base64 body. Show `"Choose a photo of your valid ID."` if no file is chosen and `"That file couldn't be read as a photo. Use a JPEG or PNG."` on a decode failure. `send()` already spreads `account`. The `email`/`password` fields are taken the same way as the `setup` flow.

- [ ] **Step 1: Write failing tests.**
  - `RegisterPageTests.test_register_page_has_form_and_id_field`: the HTML contains `data-flow="signup"`, `name="id_image"`, `face-capture`.
  - `test_register_redirects_when_signed_in`: register via the API (patched), then `GET /register` → 303 to `/`.
  - `test_setup_redirects_to_register` and `test_login_with_no_admins_redirects_to_register`.
  - `test_login_page_links_to_register`: `href="/register"` is in `/login`.
  - `test_setup_admin_api_works_without_switch`: `make_app()` with no `ALLOW_SETUP` → `/api/setup-admin` returns 200 when there are no admins.
  - In `tests/test_admin_auth_pages.py`: change `test_login_page_redirects_to_setup_when_no_admins` to expect `/register`, and replace `test_setup_page_and_setup_off_page` with nothing (the new tests cover it). `test_setup_redirects_to_login_once_an_admin_exists` now expects `/register`.
  - In `tests/test_app.py`: delete `setup_disabled_admin`, `test_first_time_setup_is_refused_when_switch_is_off`, `test_admin_bootstrap_reports_setup_switch`, and `test_setup_switch_reads_env_values`. `make_app(ALLOW_SETUP=True)` calls elsewhere can stay (it becomes an unused config key).
- [ ] **Step 2: Run** `python -m unittest discover -s tests`. Expected: the new/changed tests FAIL.
- [ ] **Step 3: Implement** the routes, template, link, JS, and switch removal. Then `grep -rn "ALLOW_SETUP\|setup_off\|setup.html" fipconnect templates admin_static .env.example README.md` must show nothing except README history wording you intentionally rewrite.
- [ ] **Step 4: Update the README.** In "Run locally" step 9 and the face paragraph: anyone can register at `/register` (email, password, valid ID photo, then a face scan that must match the ID); every account is a full admin. Say open registration is intended for this school project and isn't safe for a real deployment. Remove the `FIP_ALLOW_SETUP` instructions and the "there is no public signup" sentence.
- [ ] **Step 5: Run** `python -m unittest discover -s tests` and `node --check face_service.cjs`. Expected: all PASS.
- [ ] **Step 6: Manual check.** Start `python app.py`, open `http://admin.localhost:5000/register`, upload an ID photo, scan, and confirm you land signed in on `/`. Also confirm that a mismatched face shows the "doesn't match" message.
- [ ] **Step 7: Commit:** `git commit -m "Register page with ID upload; drop the first-time setup switch"`
