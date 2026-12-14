from fipconnect.extensions import db


class Equipment(db.Model):
    __tablename__ = "equipment"
    __table_args__ = (db.CheckConstraint("available >= 0", name="ck_equipment_available"),)

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    name_key = db.Column(db.String(100), nullable=False, unique=True)
    available = db.Column(db.Integer, nullable=False)


class EquipmentNeed(db.Model):
    __tablename__ = "equipment_needs"
    __table_args__ = (db.CheckConstraint("quantity > 0", name="ck_equipment_need_quantity"),)

    booking_id = db.Column(db.ForeignKey("bookings.id", ondelete="CASCADE"), primary_key=True)
    equipment_id = db.Column(db.ForeignKey("equipment.id", ondelete="CASCADE"), primary_key=True)
    quantity = db.Column(db.Integer, nullable=False)
