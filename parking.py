"""Database operations and parking rules for the campus website."""
from calendar import monthrange
from datetime import datetime, date
from contextlib import contextmanager
from pathlib import Path
import re
import sqlite3
import os
import time

ROOT = Path(__file__).resolve().parent
DATABASE = Path(os.environ.get("PARKING_DB_PATH", str(ROOT / "parking.sqlite3")))
RATE = 20
ZONE_PREFIXES = {"A": "S", "B": "S", "C": "F", "D": "V"}
VEHICLE_BAYS = {
    "Motorcycle": "Two-wheeler", "Scooter": "Two-wheeler",
    "Car": "Four-wheeler", "SUV": "Four-wheeler",
    "Van": "Large vehicle", "Truck": "Large vehicle", "Bus": "Large vehicle",
}
BAY_PREFIXES = {"Two-wheeler": "TW", "Four-wheeler": "FW", "Large vehicle": "LV"}
DEFAULT_CAPACITY = {"Two-wheeler": 10, "Four-wheeler": 10, "Large vehicle": 10}
MAX_ZONE_SIZE = 50
PASS_PLANS = {"Monthly": (1, 300), "Yearly": (12, 3000)}


@contextmanager
def database(write=False):
    connection = sqlite3.connect(DATABASE, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 10000")
    try:
        if write:
            connection.execute("BEGIN IMMEDIATE")
        yield connection
        connection.commit()
    finally:
        connection.close()


def initialize():
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    with database() as db:
        db.executescript((ROOT / "schema.sql").read_text())
    with database(write=True) as db:
        vehicle_columns = {row["name"] for row in db.execute("PRAGMA table_info(vehicles)")}
        if "vehicle_type" not in vehicle_columns:
            db.execute("ALTER TABLE vehicles ADD COLUMN vehicle_type TEXT NOT NULL DEFAULT 'Car'")
        columns = {row["name"] for row in db.execute("PRAGMA table_info(slots)")}
        if "enabled" not in columns:
            db.execute("ALTER TABLE slots ADD COLUMN enabled INTEGER NOT NULL DEFAULT 1")
        legacy = "bay_type" not in columns
        if legacy:
            db.execute("ALTER TABLE slots ADD COLUMN bay_type TEXT NOT NULL DEFAULT 'Four-wheeler'")
        for zone, category in [("A", "Student"), ("B", "Student"),
                               ("C", "Faculty"), ("D", "Visitor")]:
            created = db.execute("INSERT OR IGNORE INTO zones VALUES (?, ?)",
                                 (zone, category)).rowcount
            if created:
                for bay_type, count in DEFAULT_CAPACITY.items():
                    add_bays(db, zone, bay_type, count)
            elif legacy:
                used = db.execute("SELECT COUNT(*) FROM slots WHERE zone = ? AND enabled = 1",
                                  (zone,)).fetchone()[0]
                if used < MAX_ZONE_SIZE:
                    add_bays(db, zone, "Two-wheeler", 1)
                if used + 1 < MAX_ZONE_SIZE:
                    add_bays(db, zone, "Large vehicle", 1)


def add_bays(db, zone, bay_type, count):
    prefix = f"{zone}-{BAY_PREFIXES[bay_type]}-"
    existing = db.execute("SELECT MAX(code) FROM slots WHERE code LIKE ?",
                          (prefix + "%",)).fetchone()[0]
    first = int(existing.rsplit("-", 1)[1]) + 1 if existing else 1
    db.executemany("INSERT INTO slots(code, zone, bay_type) VALUES (?, ?, ?)", [
        (f"{prefix}{number:02}", zone, bay_type)
        for number in range(first, first + count)
    ])


def resize_zone(db, data):
    zone = data["zone"]
    capacity = data["capacity"]
    if zone not in ZONE_PREFIXES:
        raise ValueError("Choose a valid zone.")
    if not isinstance(capacity, dict) or capacity.keys() != BAY_PREFIXES.keys():
        raise ValueError("Enter a count for each bay type.")
    if any(type(count) is not int or count < 0 for count in capacity.values()):
        raise ValueError("Bay counts must be whole numbers of zero or more.")
    if not 1 <= sum(capacity.values()) <= MAX_ZONE_SIZE:
        raise ValueError("The zone must have between 1 and 50 total bays.")

    for bay_type, target in capacity.items():
        slots = list(db.execute("""
            SELECT slots.*, sessions.id AS session_id FROM slots
            LEFT JOIN sessions ON sessions.slot = slots.code AND sessions.exited IS NULL
            WHERE slots.zone = ? AND slots.bay_type = ? ORDER BY slots.code
        """, (zone, bay_type)))
        active = [slot for slot in slots if slot["enabled"]]
        change = target - len(active)
        if change < 0:
            free = [slot["code"] for slot in reversed(active) if slot["session_id"] is None]
            if len(free) < -change:
                raise ValueError(f"Capacity is below the number of occupied {bay_type.lower()} bays.")
            db.executemany("UPDATE slots SET enabled = 0 WHERE code = ?",
                           [(code,) for code in free[:-change]])
        elif change > 0:
            reused = [slot["code"] for slot in slots if not slot["enabled"]][:change]
            db.executemany("UPDATE slots SET enabled = 1 WHERE code = ?",
                           [(code,) for code in reused])
            add_bays(db, zone, bay_type, change - len(reused))
    return {"message": f"Zone {zone} now has {sum(capacity.values())} bays."}


def register(db, data):
    phone = data["phone"].strip()
    name = data["name"].strip()
    category = data["category"]
    vehicle_type = data["vehicle_type"]
    if vehicle_type not in VEHICLE_BAYS:
        raise ValueError("Choose a valid vehicle type.")
    plate = normalize_plate(data["plate"])
    if not re.fullmatch(r"[0-9]{10}", phone) or not 1 <= len(name) <= 80:
        raise ValueError("Enter a name and a 10-digit phone number.")
    if category not in ("Student", "Faculty", "Visitor"):
        raise ValueError("Choose a valid user category.")
    owner = db.execute("SELECT * FROM owners WHERE phone = ?", (phone,)).fetchone()
    if owner and (owner["name"].casefold() != name.casefold() or owner["category"] != category):
        raise ValueError("This phone already belongs to an owner with different details.")
    if db.execute("SELECT 1 FROM vehicles WHERE plate = ?", (plate,)).fetchone():
        raise ValueError("This vehicle is already registered.")
    db.execute("INSERT OR IGNORE INTO owners VALUES (?, ?, ?)", (phone, name, category))
    db.execute("INSERT INTO vehicles(plate, phone, vehicle_type) VALUES (?, ?, ?)",
               (plate, phone, vehicle_type))
    return {"message": f"{plate} registered."}


def normalize_plate(value):
    plate = re.sub(r"[ -]", "", value).upper()
    if not re.fullmatch(r"[A-Z0-9]{4,15}", plate):
        raise ValueError("Enter a vehicle number with 4 to 15 letters and digits.")
    return plate


def lookup(db, phone):
    owner = db.execute("SELECT * FROM owners WHERE phone = ?", (phone.strip(),)).fetchone()
    if owner is None:
        raise ValueError("No owner found. Register the owner and vehicle first.")
    vehicles = db.execute("SELECT plate, vehicle_type FROM vehicles WHERE phone = ? ORDER BY plate",
                          (phone.strip(),))
    return {**dict(owner), "vehicles": [dict(row) for row in vehicles]}


def vehicle_category(db, plate):
    vehicle = db.execute("""
        SELECT category FROM vehicles JOIN owners USING(phone) WHERE plate = ?
    """, (plate,)).fetchone()
    if vehicle is None:
        raise ValueError("Register this vehicle first.")
    return vehicle["category"]


def issue_pass(db, data):
    plate = normalize_plate(data["plate"])
    if vehicle_category(db, plate) == "Visitor":
        raise ValueError("Passes are available to students and faculty.")
    plan = data["plan"]
    if plan not in PASS_PLANS:
        raise ValueError("Choose Monthly or Yearly.")
    months, price = PASS_PLANS[plan]
    today = date.today()
    last = db.execute("SELECT MAX(expires) FROM passes WHERE plate = ?", (plate,)).fetchone()[0]
    starts = max(today, date.fromisoformat(last)) if last else today
    year, month = divmod(starts.month - 1 + months, 12)
    year += starts.year
    month += 1
    expires = date(year, month, min(starts.day, monthrange(year, month)[1]))
    db.execute("INSERT INTO passes(plate, plan, starts, expires, price) VALUES (?, ?, ?, ?, ?)",
               (plate, plan, starts.isoformat(), expires.isoformat(), price))
    return {"message": f"{plan} pass recorded for ₹{price}. Valid from {starts} until {expires} (exclusive)."}


def check_in(db, data):
    plate = normalize_plate(data["plate"])
    category = vehicle_category(db, plate)
    vehicle_type = db.execute("SELECT vehicle_type FROM vehicles WHERE plate = ?", (plate,)).fetchone()[0]
    bay_type = VEHICLE_BAYS[vehicle_type]
    if db.execute("SELECT 1 FROM sessions WHERE plate = ? AND exited IS NULL", (plate,)).fetchone():
        raise ValueError("This vehicle is already parked.")
    today = date.today().isoformat()
    now = int(time.time())
    permit = db.execute("""
        SELECT id FROM passes WHERE plate = ? AND starts <= ? AND expires > ?
    """, (plate, today, today)).fetchone()
    attempted_pass = data.get("use_pass", True)
    if type(attempted_pass) is not bool:
        raise ValueError("Choose whether to use a parking pass or pay per use.")
    if attempted_pass and not permit and db.execute(
        "SELECT 1 FROM passes WHERE plate = ? AND expires <= ?", (plate, today)
    ).fetchone():
        db.execute("INSERT INTO incidents(plate, occurred, reason) VALUES (?, ?, ?)",
                   (plate, now, "Expired pass presented at entry"))
        return {"message": "Expired pass recorded. Select pay-per-use to continue.", "notice": True}
    pass_id = permit["id"] if permit and attempted_pass else None
    # The registration category sets priority. The pass only determines billing.
    preferred = [row["id"] for row in db.execute(
        "SELECT id FROM zones WHERE category = ? ORDER BY id", (category,)
    )]
    zone_label = ("Zone " if len(preferred) == 1 else "Zones ") + " and ".join(preferred)
    slot = db.execute("""
        SELECT slots.code, slots.zone, zones.category FROM slots
        JOIN zones ON zones.id = slots.zone
        WHERE slots.bay_type = ? AND slots.enabled = 1 AND NOT EXISTS (
            SELECT 1 FROM sessions WHERE slot = slots.code AND exited IS NULL
        )
        ORDER BY CASE WHEN zones.category = ? THEN 0
                      WHEN zones.category = 'Visitor' THEN 1 ELSE 2 END,
                 slots.zone, slots.code
        LIMIT 1
    """, (bay_type, category)).fetchone()
    if slot is None:
        raise ValueError(f"{zone_label}: no {bay_type.lower()} bays available. "
                         "All compatible bays are full or unavailable across the facility.")
    db.execute("INSERT INTO sessions(plate, slot, entered, pass_id) VALUES (?, ?, ?, ?)",
               (plate, slot["code"], now, pass_id))
    billing = "covered by pass" if pass_id else f"₹{RATE} per started hour"
    overflow = slot["category"] != category
    message = f"Assigned {slot['code']} in Zone {slot['zone']} · {vehicle_type} · {billing}."
    if overflow:
        message = f"{zone_label}: no {bay_type.lower()} bays available. " + message
    return {"message": message, "zone": slot["zone"], "overflow": overflow}


def check_out(db, data):
    plate = normalize_plate(data["plate"])
    session = db.execute("SELECT * FROM sessions WHERE plate = ? AND exited IS NULL",
                         (plate,)).fetchone()
    if session is None:
        raise ValueError("No active parking session for this vehicle.")
    now = int(time.time())
    seconds = max(0, now - session["entered"])
    fee = 0 if session["pass_id"] else RATE * max(1, (seconds + 3599) // 3600)
    db.execute("UPDATE sessions SET exited = ?, fee = ? WHERE id = ?",
               (now, fee, session["id"]))
    minutes, remainder = divmod(seconds, 60)
    return {"message": f"{plate} checked out after {minutes}m {remainder}s. Fee ₹{fee}. Slot {session['slot']} released."}



def log_incident(db, data):
    plate = normalize_plate(data["plate"])
    reason = data["reason"]
    allowed = {
        "Unauthorized parking",
        "Wrong bay type",
        "Blocked access",
        "Parking in a reserved bay",
        "Other rule violation",
    }
    if reason not in allowed:
        raise ValueError("Choose a valid violation type.")
    if db.execute("SELECT 1 FROM vehicles WHERE plate = ?", (plate,)).fetchone() is None:
        raise ValueError("Register the vehicle before logging a violation.")
    db.execute("INSERT INTO incidents(plate, occurred, reason) VALUES (?, ?, ?)",
               (plate, int(time.time()), reason))
    return {"message": f"Violation recorded for {plate}."}

def dashboard(db, selected_date):
    day = date.fromisoformat(selected_date) if selected_date else date.today()
    now = datetime.now()
    start = int(datetime.combine(day, datetime.min.time()).timestamp())
    end = int(datetime.combine(date.fromordinal(day.toordinal() + 1), datetime.min.time()).timestamp())
    slots = [dict(row) for row in db.execute("""
        SELECT slots.code, slots.zone, zones.category, slots.bay_type, sessions.plate, vehicles.vehicle_type
        FROM slots JOIN zones ON zones.id = slots.zone
        LEFT JOIN sessions ON sessions.slot = slots.code AND sessions.exited IS NULL
        LEFT JOIN vehicles ON vehicles.plate = sessions.plate
        WHERE slots.enabled = 1 ORDER BY slots.zone, slots.code
    """)]
    history = list(db.execute("""
        SELECT sessions.*, slots.zone, vehicles.vehicle_type
        FROM sessions JOIN slots ON slots.code = sessions.slot
        JOIN vehicles ON vehicles.plate = sessions.plate
        WHERE entered < ? AND (exited IS NULL OR exited >= ?) ORDER BY entered DESC, id DESC
    """, (end, start)))
    zones = sorted({slot["zone"] for slot in slots})
    hourly = []
    if day <= now.date():
        for hour in range(now.hour + 1 if day == now.date() else 24):
            sample = int(datetime.combine(day, datetime.min.time().replace(hour=hour)).timestamp())
            occupied = [row for row in history if row["entered"] <= sample
                        and (row["exited"] is None or sample < row["exited"])]
            hourly.append({"hour": hour, **{
                zone: sum(row["zone"] == zone for row in occupied) for zone in zones
            }})
    traffic = [{
        "zone": zone,
        "entries": sum(row["zone"] == zone and start <= row["entered"] < end for row in history),
        "exits": sum(row["zone"] == zone and row["exited"] is not None
                     and start <= row["exited"] < end for row in history)
    } for zone in zones]
    return {"date": day.isoformat(), "slots": slots, "hourly": hourly, "traffic": traffic,
            "sessions": [dict(row) for row in history[:30]],
            "incidents": [dict(row) for row in db.execute("""
                SELECT * FROM incidents WHERE occurred >= ? AND occurred < ?
                ORDER BY occurred DESC, id DESC LIMIT 30
            """, (start, end))]}
