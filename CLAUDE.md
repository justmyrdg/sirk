# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

FIPConnect: a Flask + PostgreSQL app for **corporate-only** event inquiries, bookings, availability and analytics. Clients have no accounts (they track inquiries by an `FIP-XXXXXXXX` code); only administrators sign in, with password **and** a live face scan. README.md is the authoritative description of user-facing behavior and security rules — keep it in sync when behavior changes.

## Commands

```sh
python -m pip install -r requirements.txt
npm install                                   # face-recognition service deps (Node)
flask --app app db upgrade                    # apply migrations
python app.py                                 # dev server (FLASK_DEBUG=1 for debug)

python -m unittest discover -s tests          # full suite
python -m unittest tests.test_step_up         # one module
python -m unittest tests.test_step_up.StepUpTests.test_name   # one test

flask --app app db migrate -m "describe the change"   # after editing models; review the file in migrations/versions/
flask --app app allow-face-reset EMAIL | clear-face EMAIL | import-json
```

Settings come from `.env` (see `.env.example`); `app.py` loads it itself. Tests need `TEST_DATABASE_URL` pointing at a **separate** database — the harness wipes it and refuses to run if it equals `DATABASE_URL`. No linter is configured.

## Architecture

- `app.py` → `fipconnect.create_app()` (`fipconnect/__init__.py`): config, SQLAlchemy/Flask-Migrate, blueprints, Jinja filters (`views.py`), global error handlers, CLI.
- **Two sites, one app, split by Host header.** The client site and the admin site (`FIP_ADMIN_HOST`, default `admin.localhost`, accepted only from loopback when not configured) share routes; `/` is the client home or the admin dashboard depending on host. Admin routes use decorators in `services/security.py` (`admin_host_only`, `page_admin_required`, `admin_page_host`, `admin_required`) and return 404 on the client host. Admin-only JS lives in `admin_static/` (served via `/admin-static/` on the admin host only); client JS/CSS in `static/`. Loopback IPs redirect to `localhost`.
- **MVC layout:** `models/` (SQLAlchemy tables; `seed_defaults` inserts starting services/landing text), `controllers/` (one blueprint per area; see the docstring in `controllers/__init__.py`), `services/` (business logic). Pages are server-rendered Jinja in `templates/`; every form must work without JavaScript except the face camera. CSRF is enforced globally by a `before_request` hook; templates call `csrf_token()`.
- **Errors:** services raise `ValidationError` via `services/errors.reject(message, status)`; controllers catch it and show `message` to the user as-is. App-level handlers turn DB outages, `StaleDataError` (concurrent edit → 409) and `RuntimeError` into the error page or JSON (`wants_json()`).
- **Face recognition** (`services/face.py`) calls a separate Node process, `face_service.cjs` (`@vladmandic/face-api`), which Flask spawns lazily on `127.0.0.1:5018` and authenticates with a bearer token derived from the Flask secret key. Only encrypted 128-value descriptors are stored, keyed from `instance/secret.key` / `FIPCONNECT_SECRET_KEY` — changing that key makes saved faces unreadable.
- **Auth flows:** two-step login (password, then face within 5 min, 5-failure lockout); "step-up" face confirmation (`services/step_up.py`) before adding admins or re-enrolling, single-use enforced server-side; open 3-step registration (`services/registration.py`, `PendingRegistration` stores only code hashes) with email + SMS codes, then ID photo matched against a live scan.
- **Corporate only:** `services/inquiries._clean` requires a `company` name. Default services/landing text live in `models/defaults.py`; migrations seed literal copies (0001, updated by 0006 and 0007), and `tests/test_migrations.py` asserts a fresh upgrade equals the defaults — change both together.
- **Notifications** (`services/notifications.py`): SMTP email and SMS Gate; failures are logged, never block the save.
- **Time:** booking rules and display use Philippine time (`metrics.PH_TIME`, `local_today`); stored naive datetimes are UTC. Use the Jinja filters in `views.py` (`date_ph`, `datetime_ph`, `time_ago`, `peso`, …) rather than formatting in templates.

## Tests

`tests/base.py`'s `DatabaseTestCase` builds the schema once with `create_all`, truncates + reseeds before each test, and strips real SMTP/SMS settings from the environment (tests must never send real messages). Tests fake the face service with `patch.object(face, "extract_face_embedding" / "verify_face_embedding", ...)` and control time with `patch.object(security|step_up, "now", ...)`. `tests/test_migrations.py` checks migrations against the models, so schema changes need a migration.

## Project workflow

Features are planned as design specs and plans in `docs/superpowers/specs/` and `docs/superpowers/plans/` (dated), with execution ledgers in `.superpowers/sdd/`. Check the relevant spec before changing an existing feature.
