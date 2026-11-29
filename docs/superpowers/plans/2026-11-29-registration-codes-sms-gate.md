# Registration Codes + SMS Gate Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Registration sends a 6-digit code by email and another by SMS, and both must be entered before the ID + face step. All SMS goes through SMS Gate instead of Twilio.

**Architecture:** `notifications.py` gains a generic SMS Gate sender and a code email/SMS. A new `pending_registrations` table holds the code hashes and the password hash. The session keeps only the pending row's random id. The registration pages become 3 server-rendered steps. `/api/register` (ID + face) now reads email, phone and password from a *verified* pending row.

**Tech Stack:** Flask, SQLAlchemy/Alembic, Jinja, smtplib, urllib (SMS Gate REST), unittest.

**Spec:** `docs/superpowers/specs/2026-11-29-registration-codes-sms-gate-design.md`

## Global Constraints

- SMS Gate: `POST {SMSGATE_URL or https://api.sms-gate.app/3rdparty/v1}/messages`, HTTP Basic `SMSGATE_USERNAME:SMSGATE_PASSWORD`, JSON `{"textMessage": {"text": ...}, "phoneNumbers": ["+63..."]}` plus `"deviceId"` when `SMSGATE_DEVICE_ID` is set. Any 2xx response counts as success. **The request must send `User-Agent: FIPConnect/1.0`** (Cloudflare refuses Python's default with error 1010; this was verified).
- Credentials live only in `.env`. `.env.example` gets placeholders.
- Codes: 6 digits from `secrets.randbelow`. They are stored as an HMAC-SHA256 of the code with `app.secret_key`, never in plain text and never in the cookie. The TTL is 600 s, resend needs 60 s since the last send, and the 5th wrong try deletes the pending row.
- Phone input is `09XXXXXXXXX`, `9XXXXXXXXX` or `+63…`, normalised to E.164 with the same rules as the existing client SMS.
- Tests must never send real email or SMS. Add `SMSGATE_USERNAME`, `SMSGATE_PASSWORD`, `SMSGATE_DEVICE_ID` and `SMSGATE_URL` to `REAL_NOTIFICATION_SETTINGS` in `tests/base.py`, and add them to `tests/test_no_real_notifications.py` in place of the Twilio keys.
- Run tests with `venv/Scripts/python -m unittest discover -s tests`.

## Review Focus

- A user's verify step expires (10 min) while they're on the page. Submitting must send them back to `/register` with "Your codes expired. Start again.", never a 500. Test in Task 3.
- The browser's back button returns them to `/register` after verifying. Re-submitting starts a fresh pending row, and the old row is deleted (only one per session). Test in Task 2.
- SMS Gate is down or returns 4xx/5xx while the codes are being sent. They see "Couldn't send the code. Try again.", and no pending row is left behind. Test in Task 3.
- Someone goes to `/register/identity` or POSTs `/api/register` without verified codes. The page redirects to `/register`, and the API returns 403 "Verify your email and phone first." Test in Task 3.
- Email already taken at step 1 returns a clear error at step 1, before any code is sent. Test in Task 3.

---

### Task 1: SMS Gate sender and code messages

**Files:**
- Modify: `fipconnect/services/notifications.py`
- Create: `templates/email/verification_code.html` (same header, logo and colours as `status_update.html`; shows the code large, in monospace, plus "This code expires in 10 minutes. If you didn't try to register, ignore this email.")
- Modify: `tests/base.py`, `tests/test_no_real_notifications.py`, `tests/test_inquiry_remarks.py` (its SMS tests move to SMS Gate)
- Create: `tests/test_sms_gate.py`

**Interfaces:**
- Produces:
  - `normalise_phone(raw) -> str | None`: returns E.164 or None. Extracted from `send_client_sms`.
  - `send_sms(to_number: str, body: str) -> bool`. Returns False (and logs) if SMS Gate isn't configured. Raises `urllib.error.URLError`/`HTTPError` on transport or HTTP failure, so callers decide.
  - `smtp_configured() -> bool` and `send_email(message: EmailMessage) -> bool`, extracted from `send_client_email`. `send_email` returns False when not configured. It sets `From` itself.
  - `send_code_email(email: str, code: str) -> bool`. Subject: `"FIPConnect registration code: {code}"`. Has plain text plus the HTML template.
  - `send_code_sms(phone: str, code: str) -> bool`. Body: `"Your FIPConnect registration code is {code}. It expires in 10 minutes. Don't share it."`
  - `send_client_sms(...)` keeps its signature and message text, now built on `normalise_phone` and `send_sms`. All Twilio code is removed.

- [ ] **Step 1: Write failing tests** in `tests/test_sms_gate.py` (patch `notifications.urllib.request.urlopen`, with the env set via `patch.dict`):
  - `test_send_sms_posts_json_with_basic_auth_and_user_agent`: the URL ends `/3rdparty/v1/messages`. The JSON has `textMessage.text == body`, `phoneNumbers == ["+639171234567"]` and `deviceId == "DEV"`. The headers include `Authorization: Basic base64("U:P")`, `User-Agent: FIPConnect/1.0` and `Content-Type: application/json`.
  - `test_send_sms_without_device_id_omits_it`.
  - `test_send_sms_unconfigured_returns_false_and_does_not_call`.
  - `test_normalise_phone`: `"0917 123-4567"` gives `"+639171234567"`, `"9171234567"` gives the same, `"+639171234567"` stays the same, and `"123"` gives None.
  - `test_code_sms_text`: the body contains the code and "expires in 10 minutes".
  - `test_code_email_has_code_in_subject_html_and_plain`: patch `smtplib.SMTP` as in `tests/test_notifications.py`.
  - `test_client_sms_uses_sms_gate`: `send_client_sms({"phone": "09171234567", "reference": "FIP-1", "eventName": "E"}, "Approved")` posts to SMS Gate, with "APPROVED" and "FIP-1" in the text.
- [ ] **Step 2: Update the existing SMS tests.** In `tests/test_inquiry_remarks.py`, replace `TWILIO_ENV` with `SMSGATE_ENV = {"SMSGATE_USERNAME": "U", "SMSGATE_PASSWORD": "P"}` and read the body from `json.loads(request.data)["textMessage"]["text"]` instead of `parse_qs`. The assertions about the text stay as they are.
- [ ] **Step 3: Run** `venv/Scripts/python -m unittest tests.test_sms_gate tests.test_inquiry_remarks`. Expected: FAIL.
- [ ] **Step 4: Implement** the functions and the template. Update `.env.example`: replace the Twilio block with an SMS Gate block (placeholders) and a comment pointing to the SMS Gate app → Cloud server for the username and password.
- [ ] **Step 5: Run** the full suite. Expected: all PASS.
- [ ] **Step 6: Commit:** `git commit -m "Send SMS through SMS Gate; add registration code email and SMS"`

### Task 2: Pending registrations

**Files:**
- Create: `fipconnect/models/pending_registration.py`, exported from `fipconnect/models/__init__.py`
- Modify: `fipconnect/models/admin.py` (`phone = db.Column(db.String(20))`)
- Create: `migrations/versions/0005_pending_registrations.py` (`down_revision='0004'`)
- Create: `fipconnect/services/registration.py`
- Test: `tests/test_registration_codes.py`

**Interfaces:**
- `PendingRegistration` (table `pending_registrations`) has these columns:
  - `id String(64)` primary key: `secrets.token_urlsafe(32)`
  - `email String(254)`
  - `phone String(20)`
  - `password_hash Text`
  - `email_code_hash String(64)`
  - `sms_code_hash String(64)`
  - `attempts Integer` default 0
  - `sent_at DateTime(tz)`
  - `expires_at DateTime(tz)`
  - `verified_at DateTime(tz)` nullable
  - `created_at DateTime(tz)`
- `fipconnect/services/registration.py` holds the constants `CODE_TTL_SECONDS = 600`, `RESEND_SECONDS = 60` and `MAX_ATTEMPTS = 5`, and `class RegistrationError(Exception)` (its message is shown to the user). It has these functions:
  - `start(email, phone, password, replacing_id=None) -> PendingRegistration`:
    - Validates the email and password with the same rules as `read_account` in `controllers/auth.py`. Move that check to `services/accounts.py` as `valid_account(email, password) -> tuple|None` and import it in both places.
    - Normalises the phone. An invalid phone raises `"Enter a valid mobile number, like 09171234567."`.
    - Raises if the email is taken: `"An account with this email already exists."`.
    - Deletes the row `replacing_id`.
    - Creates the row with fresh codes and sends both codes (email first, then SMS). If either send returns False or raises, it rolls back and raises `RegistrationError("Couldn't send the code. Try again.")`. It commits only after both are sent.
  - `resend(pending) -> None`: raises `RegistrationError("Wait a minute before asking for new codes.")` if less than `RESEND_SECONDS` has passed since `sent_at`. Otherwise it makes new codes, resets the expiry, sends, and commits. A failed send raises the same "Couldn't send" error and keeps the old codes.
  - `verify(pending, email_code, sms_code) -> bool`:
    - Expired: deletes the row and raises `RegistrationError("Your codes expired. Start again.")`.
    - Both codes match (constant-time compare after stripping spaces): sets `verified_at` and returns True.
    - Otherwise: `attempts += 1`. On reaching `MAX_ATTEMPTS` it deletes the row and raises `RegistrationError("Too many wrong codes. Start again.")`. Below that it returns False.
  - `get(pending_id) -> PendingRegistration | None` treats expired rows as None.
  - `verified(pending_id) -> PendingRegistration | None` returns the row only if it is verified and not expired.

- [ ] **Step 1: Write failing tests** in `tests/test_registration_codes.py`. Patch `notifications.send_code_email` and `send_code_sms` to return True and capture the codes from their call args. Freeze time by patching `registration.now`, a module-level `now()` helper.
  - `test_start_sends_both_codes_and_stores_only_hashes`: neither code appears in any column, and the password is stored as a werkzeug hash.
  - `test_start_rejects_bad_phone_taken_email_short_password`: each case raises `RegistrationError` with the message above, and nothing is sent.
  - `test_start_send_failure_leaves_nothing`: SMS returns False, then a `URLError` is raised. Both times the message is "Couldn't send the code. Try again." and the row count stays 0.
  - `test_start_replacing_deletes_old_row`.
  - `test_verify_both_codes_right`: `verified_at` is set and `verified(id)` returns the row.
  - `test_verify_one_code_wrong_counts_attempt`, and `test_fifth_wrong_try_deletes`.
  - `test_verify_expired_raises_and_deletes`: at 601 s.
  - `test_resend_cooldown_and_new_codes`: at 30 s it raises. At 61 s the new codes differ and the old ones no longer verify.
- [ ] **Step 2: Run** `venv/Scripts/python -m unittest tests.test_registration_codes`. Expected: FAIL (ImportError).
- [ ] **Step 3: Implement** the model, the `Admin.phone` column, the migration (it creates the table and adds `admins.phone`), and the service.
- [ ] **Step 4: Run** `venv/Scripts/python -m unittest tests.test_registration_codes tests.test_migrations`. Expected: PASS.
- [ ] **Step 5: Commit:** `git commit -m "Pending registrations with email and SMS codes"`

### Task 3: Three-step registration pages and API

**Files:**
- Modify: `fipconnect/controllers/admin_pages.py`, `fipconnect/controllers/auth.py`
- Modify: `templates/admin/register.html` (step 1)
- Create: `templates/admin/register_verify.html`, `templates/admin/register_identity.html`
- Modify: `admin_static/admin.js` (flow `signup` is now an ID + face form with no account fields)
- Modify: `fipconnect/services/accounts.py` (`new_admin(..., phone=None, password_hash=None)`: when a `password_hash` is given, use it as is)
- Modify: `README.md`
- Test: `tests/test_registration.py` (update `RegisterApiTests` to verify first), `tests/test_registration_codes.py` (page tests)

**Interfaces:**
- Session key `pending_registration_id`.
- `GET /register`: if signed in, redirect to `/`. Otherwise render step 1 with the fields email, phone (`type="tel"`, `inputmode="numeric"`, placeholder `09171234567`), password and confirm, through a normal CSRF `<form method="post">`.
- `POST /register`:
  - If CSRF fails, re-render with `SESSION_EXPIRED`.
  - If the passwords don't match, show "The passwords do not match.".
  - Otherwise call `registration.start(..., replacing_id=session.get(...))`. A `RegistrationError` re-renders step 1 with the message and keeps the email and phone filled in. On success, store the id in the session and redirect 303 to `/register/verify`.
- `GET /register/verify`: with no `get()` row, redirect to `/register`. Otherwise render the email code and SMS code fields, showing "Sent to {email} and {masked phone, e.g. +63917•••4567}", with a resend form.
- `POST /register/verify`:
  - True: redirect 303 to `/register/identity`.
  - False: re-render with "One or both codes are wrong."
  - `RegistrationError`: clear the session key and render step 1 with the message (status 400).
- `POST /register/resend`: calls `resend`, then re-renders verify with "New codes sent." or with the error.
- `GET /register/identity`: with no `verified()` row, redirect to `/register`. Otherwise render the ID input plus the camera, with `data-flow="signup" data-next="/"`.
- `POST /api/register`: needs `registration.verified(session id)`, otherwise 403 `"Verify your email and phone first."`. It no longer reads email or password from the payload. The rest is unchanged: ID face, live face, match, then a second email-taken check. It creates the admin with the row's `email`, `phone` and `password_hash`, deletes the pending row in the same commit, pops the session key, then calls `sign_in`.
- `admin.js`: for a form with `input[name=id_image]` and no `email` field, `account = {}` and only `idImage` is added. The password-confirm check is skipped when the form has no `confirm` field.

- [ ] **Step 1: Update and write the failing tests.**
  - In `tests/test_registration.py`, add a helper `verify_codes(email, phone="09171234567")` that POSTs `/register` (patched code senders capture the codes) and then `/register/verify`. `RegisterApiTests.register()` calls it first, unless a new `skip_verify=True` flag is set. Payloads drop email and password. `test_duplicate_during_scan_409` and the others keep their meaning.
  - `test_api_register_without_verified_codes_403` uses `skip_verify=True`.
  - `test_admin_saved_with_phone_and_pending_row_removed`.
  - In `tests/test_registration_codes.py`, add `RegisterPagesTests`:
    - `test_step1_sends_codes_and_redirects_to_verify`
    - `test_step1_taken_email_shows_error_no_send`
    - `test_step1_send_failure_shows_error_and_no_row`
    - `test_step1_password_mismatch`
    - `test_verify_wrong_then_right`
    - `test_verify_expired_goes_back_to_step1`
    - `test_identity_without_verify_redirects`
    - `test_identity_after_verify_has_signup_flow_and_id_field`
    - `test_resend_too_soon_message`
    - `test_masked_phone_shown`
  - Update `RegisterPageTests.test_register_page_has_form_and_id_field` to check `/register/identity` after verifying.
- [ ] **Step 2: Run** the full suite. Expected: the new and updated tests FAIL.
- [ ] **Step 3: Implement** the routes, templates, API change, `new_admin` parameters and JS.
- [ ] **Step 4: Update the README.** Describe the registration steps (codes by email and SMS, then ID and face) and the SMS Gate setup: the SMS Gate Android app, Cloud server credentials in `.env`, and the phone must be online. Replace all Twilio mentions, and update the Render env var list.
- [ ] **Step 5: Run** the full suite and `node --check admin_static/admin.js`. Expected: PASS.
- [ ] **Step 6: Commit:** `git commit -m "Registration: verify email and phone with codes before ID and face"`
