# Registration verification codes (email + SMS) and SMS Gate — design

## Intent
Admin registration should prove the email and the mobile number really belong to the
person registering: a 6-digit code goes to each, and both must be entered before the
ID + face step. All SMS moves from Twilio (never configured) to SMS Gate, so client
inquiry texts actually send too. School project.

## Flow
1. `/register`: email, mobile (`09…`, normalised to +63 like client SMS), password + confirm.
   Continue → server creates a pending registration and sends an email code and an SMS code.
2. `/register/verify`: enter both codes. "Resend codes" allowed once per 60 s.
   Codes expire after 10 minutes; 5 wrong tries cancels the pending registration.
3. `/register/identity`: ID upload + live face scan (existing `/api/register` logic). The
   account is created with the phone saved; the pending registration is deleted.

## Decisions
- Codes live server-side in a new `pending_registrations` table (code hashes, email, phone,
  password hash, expiry, attempts, verified time, last send time). The session holds only
  the pending id. Never codes in the cookie (it is readable).
- `/api/register` no longer takes email/password; it uses the verified pending registration
  in the session, and refuses without one.
- SMS Gate replaces Twilio for all SMS. Settings in `.env` only: `SMSGATE_USERNAME`,
  `SMSGATE_PASSWORD`, optional `SMSGATE_DEVICE_ID`, optional `SMSGATE_URL`.
  Client texts are skipped if unset (as today); registration refuses if email or SMS can't be sent.
- Sending failure → "Couldn't send the code. Try again." and nothing is kept.
- Code email uses the existing branded email look.
- `Admin.phone` column added (nullable: existing admins have none).

## Non-goals
Changing phone/email after registering; codes at login; Twilio fallback.

## Approaches
- **Server-side pending table (picked).** Codes can't be read or brute-forced offline.
- Signed session cookie: readable by the user, a 6-digit hash is trivially cracked.
- Create the account first, unverified: leaves half-made admin accounts around.
