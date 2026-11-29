"""Admin site pages (admin host only)."""

from flask import Blueprint, current_app, g, redirect, render_template, request, session

from fipconnect.services import registration, step_up
from fipconnect.services.accounts import admin_count, authenticate
from fipconnect.services.security import (
    SESSION_EXPIRED,
    admin_page_host,
    begin_pending,
    current_admin,
    enroll_only_ok,
    is_enroll_only,
    page_admin_required,
    pending_admin,
    sign_in,
)

SIGN_IN_TIMED_OUT = "Sign-in timed out. Enter your password again."

bp = Blueprint("admin_pages", __name__)


def admin_page(template, status=200, **context):
    context.setdefault("current_admin", current_admin())
    context.setdefault("client_url", current_app.config["CLIENT_URL"])
    context.setdefault("error", None)
    return render_template(template, **context), status


# ---- Sign-in, setup, sign-out ---------------------------------------------

@bp.get("/login")
@admin_page_host
def login():
    if admin_count() == 0:
        return redirect("/register", code=303)
    if current_admin() is not None:
        return redirect("/", code=303)
    # Back at the password ("Start over"): drop any half-finished sign-in.
    session.pop("pending_admin_id", None)
    session.pop("pending_at", None)
    error = SIGN_IN_TIMED_OUT if request.args.get("expired") == "1" else None
    return admin_page("admin/login.html", email="", error=error)


@bp.post("/login")
@admin_page_host
def login_submit():
    email = request.form.get("email", "").strip()
    if g.get("csrf_failed"):
        return admin_page("admin/login.html", 400, email=email, error=SESSION_EXPIRED)
    admin = authenticate(email, request.form.get("password", ""))
    if admin is None:
        return admin_page("admin/login.html", 401, email=email, error="Incorrect email or password.")
    if step_up.has_usable_face(admin):
        # The password alone doesn't sign in: a face scan finishes it.
        begin_pending(admin)
        return redirect("/login/face", code=303)
    # No face that can be checked: signed in only to enroll one.
    sign_in(admin, enroll_only=True)
    return redirect("/account/face", code=303)


@bp.get("/login/face")
@admin_page_host
def login_face_page():
    if current_admin() is not None:
        return redirect("/", code=303)
    if pending_admin() is None:
        return redirect("/login?expired=1", code=303)
    return admin_page("admin/login_face.html")


@bp.post("/logout")
@admin_page_host
def logout():
    # Always sign out, even with an outdated form token (e.g. the admin signed
    # in again in another tab): someone pressing "Log out" must end up signed
    # out, and a forged logout can do no harm beyond that.
    session.clear()
    return redirect("/login", code=303)


@bp.get("/setup")
@admin_page_host
def setup():
    # First-time setup is now ordinary registration.
    return redirect("/register", code=303)


# ---- Registration: details -> email + SMS codes -> ID + face ---------------

PENDING = "pending_registration_id"


def masked(phone):
    return phone[:6] + "•••" + phone[-4:]


def register_page(status=200, error=None, email="", phone=""):
    return admin_page("admin/register.html", status, error=error, email=email, phone=phone)


def verify_page(pending, status=200, error=None, sent=None):
    return admin_page("admin/register_verify.html", status, error=error, sent=sent,
                      email=pending.email, masked_phone=masked(pending.phone))


@bp.get("/register")
@admin_page_host
def register():
    if current_admin() is not None:
        return redirect("/", code=303)
    return register_page()


@bp.post("/register")
@admin_page_host
def register_submit():
    email = request.form.get("email", "").strip()
    phone = request.form.get("phone", "").strip()
    if g.get("csrf_failed"):
        return register_page(400, SESSION_EXPIRED, email, phone)
    password = request.form.get("password", "")
    if password != request.form.get("confirm", ""):
        return register_page(400, "The passwords do not match.", email, phone)
    try:
        pending = registration.start(email, phone, password, replacing_id=session.get(PENDING))
    except registration.RegistrationError as error:
        return register_page(400, str(error), email, phone)
    session[PENDING] = pending.id
    return redirect("/register/verify", code=303)


@bp.get("/register/verify")
@admin_page_host
def register_verify():
    pending = registration.get(session.get(PENDING))
    if pending is None:
        return redirect("/register", code=303)
    return verify_page(pending)


@bp.post("/register/verify")
@admin_page_host
def register_verify_submit():
    pending = registration.get(session.get(PENDING))
    if pending is None:
        pending_id = session.pop(PENDING, None)
        if pending_id and registration.exists(pending_id):
            # Expired: say so (and clear it) rather than silently starting over.
            registration.discard(pending_id)
            return register_page(400, registration.EXPIRED)
        return redirect("/register", code=303)
    if g.get("csrf_failed"):
        return verify_page(pending, 400, SESSION_EXPIRED)
    try:
        ok = registration.verify(pending, request.form.get("email_code"), request.form.get("sms_code"))
    except registration.RegistrationError as error:
        session.pop(PENDING, None)
        return register_page(400, str(error))
    if not ok:
        return verify_page(pending, 400, "One or both codes are wrong.")
    return redirect("/register/identity", code=303)


@bp.post("/register/resend")
@admin_page_host
def register_resend():
    pending = registration.get(session.get(PENDING))
    if pending is None:
        return redirect("/register", code=303)
    if g.get("csrf_failed"):
        return verify_page(pending, 400, SESSION_EXPIRED)
    try:
        registration.resend(pending)
    except registration.RegistrationError as error:
        return verify_page(pending, 400, str(error))
    return verify_page(pending, sent="New codes sent.")


@bp.get("/register/identity")
@admin_page_host
def register_identity():
    if current_admin() is not None:
        return redirect("/", code=303)
    if registration.verified(session.get(PENDING)) is None:
        return redirect("/register", code=303)
    return admin_page("admin/register_identity.html")


# ---- Account pages (camera) -------------------------------------------------

@bp.get("/admins/new")
@page_admin_required
def new_admin():
    return admin_page("admin/admin_new.html", added=request.args.get("added") == "1", **step_up_context())


@bp.get("/account/face")
@page_admin_required
@enroll_only_ok
def face_enroll():
    return admin_page("admin/face_enroll.html", updated=request.args.get("updated") == "1",
                      enroll_only=is_enroll_only(), **step_up_context())


def step_up_context():
    """Whether the 'confirm it's you' step is done, and how it can be done."""
    admin = current_admin()
    return {
        "step_up_left": step_up.seconds_left(admin),
        "step_up_method": step_up.method(),
        "usable_face": step_up.has_usable_face(admin),
        "reset_allowed": step_up.reset_allowed(admin),
    }
