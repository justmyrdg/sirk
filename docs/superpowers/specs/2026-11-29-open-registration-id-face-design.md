# Open admin registration with ID + face match — design

## Intent
School project. Anyone can register on the admin host and becomes a full admin.
Registration requires uploading a valid ID and a live face scan that must match the
face on the ID. The user accepts the risk of open admin sign-up.

## Goals
- Public `/register` page on the admin host, linked from `/login`.
- Steps: email + password → upload ID photo (JPEG/PNG; browser downscales large photos) → live camera scan.
- Server refuses unless: email free, password ≥ 8 chars, a face is found on the ID
  (largest face used — IDs may carry a small secondary "ghost" photo), the live scan has
  exactly one face, and it matches the ID face.
- On success: create admin; live scan becomes the login face template; ID image stored
  encrypted (same Fernet key derivation as faces); sign the new admin in.
- `FIP_ALLOW_SETUP` gate removed; `/setup` redirects to `/register`.

## Non-goals
- Viewing stored IDs in the UI, OCR of ID text, liveness detection.
- Changing login (stays password → face scan) or "Add admin" (unchanged, no ID).

## Anti-goals
- Saving anything when any check fails.
- Breaking existing admins who have no ID on file.

## Approaches
- **A. Face match ID ↔ live scan (picked).** Reuses the existing face service; a real check.
- B. Upload-only. Simplest, verifies nothing.
- C. OCR name/ID number. New dependency, unreliable on phone photos.

## Builder's calls
- Match threshold: same as login to start.
- ID upload size limit (server) and downscale target (browser).
- Migration adds nullable `id_document` (encrypted) and `id_uploaded_at` to `admins`.
- Face service gains an "ID" extract mode that picks the largest face instead of rejecting multiple faces.
