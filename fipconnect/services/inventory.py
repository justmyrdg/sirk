"""Reusable stock and event requirements. FIP reserves a whole date per booking."""
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from fipconnect.extensions import db
from fipconnect.models import Booking, Equipment, EquipmentNeed
from fipconnect.services.errors import reject
from fipconnect.services.metrics import local_today


def upcoming_needs(today):
    return db.session.execute(
        select(Booking, Equipment, EquipmentNeed.quantity)
        .select_from(EquipmentNeed)
        .join(Booking, Booking.id == EquipmentNeed.booking_id)
        .join(Equipment, Equipment.id == EquipmentNeed.equipment_id)
        .where(Booking.status == "Confirmed", Booking.date >= today)
        .order_by(Booking.date, Equipment.name_key)
    ).all()


def quantity(value):
    try:
        count = int(value)
    except (TypeError, ValueError):
        reject("Enter a whole quantity.")
    if not 0 <= count <= 2_147_483_647:
        reject("Enter a quantity from 0 to 2,147,483,647.")
    return count


def set_stock(form):
    name = form.get("name", "").strip()
    if not name or max(len(name), len(name.casefold())) > 100:
        reject("Enter an equipment name of up to 100 characters.")
    available = quantity(form.get("available"))
    statement = insert(Equipment).values(name=name, name_key=name.casefold(), available=available)
    db.session.execute(statement.on_conflict_do_update(index_elements=[Equipment.name_key],
                                                       set_={"available": available}))
    db.session.commit()


def set_need(form):
    needed = quantity(form.get("quantity"))
    booking = db.session.get(Booking, form.get("booking_id", ""), with_for_update=True)
    if not booking or booking.status != "Confirmed" or booking.date < local_today():
        reject("Choose an upcoming confirmed booking.")
    item_id = quantity(form.get("equipment_id"))
    if db.session.get(Equipment, item_id) is None:
        reject("Choose an item from inventory.")
    key = {"booking_id": booking.id, "equipment_id": item_id}
    if needed:
        statement = insert(EquipmentNeed).values(**key, quantity=needed)
        db.session.execute(statement.on_conflict_do_update(index_elements=list(key), set_={"quantity": needed}))
    else:
        existing = db.session.get(EquipmentNeed, key)
        if existing:
            db.session.delete(existing)
    db.session.commit()
