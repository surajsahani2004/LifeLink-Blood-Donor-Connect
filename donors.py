"""LifeLink's local fictional directory. All times are UTC Unix seconds."""

from datetime import date, datetime, timedelta, timezone
import math
import sqlite3

WINDOW = 2 * 60 * 60
RADII = (5, 10, 20)
MUMBAI = timezone(timedelta(hours=5, minutes=30))
HOSPITALS = ("Lotus Arc Demo Hospital", "Banyan Vale Demo Hospital",
             "Harbourlight Demo Hospital", "Coral Grove Demo Hospital")
URGENCIES = ("Routine", "Urgent", "Critical")
GROUPS = ("A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-")
# Approximate search centres. Pins use synthetic offsets, never device locations.
AREAS = {
    "Dadar": (19.0178, 72.8478),
    "Andheri": (19.1197, 72.8464),
    "Bandra": (19.0596, 72.8295),
    "Byculla": (18.9766, 72.8338),
    "Chembur": (19.0522, 72.9005),
    "Colaba": (18.9067, 72.8147),
    "Kurla": (19.0726, 72.8845),
    "Mahim": (19.0352, 72.8395),
    "Matunga": (19.0269, 72.8553),
    "Parel": (19.0060, 72.8415),
    "Powai": (19.1176, 72.9060),
    "Worli": (19.0004, 72.8174),
}

# Alias, group, locality, check-in age (minutes), synthetic north/east offsets
# in thousandths of a degree. None means paused.
SAMPLES = [
    ("Mira S.", "O+", "Dadar", 10, 3, -4),
    ("Kabir R.", "O+", "Dadar", 35, 11, -8),
    ("Tara M.", "O+", "Dadar", None, 4, 3),
    ("Dev K.", "O+", "Dadar", 120, -7, 5),
    ("Ravi P.", "O-", "Dadar", 5, -9, -6),
    ("Noor A.", "AB-", "Parel", 15, 4, 1),
    ("Isha N.", "O+", "Bandra", 2, 5, -4),
    ("Arjun K.", "B+", "Dadar", 18, 6, 4),
    ("Avi M.", "A+", "Parel", 7, -8, 3),
    ("Zoya H.", "A-", "Bandra", 20, 3, 9),
    ("Jai R.", "B+", "Parel", 30, -4, -5),
    ("Leela B.", "B-", "Dadar", 25, -11, 9),
    ("Ananya D.", "A+", "Dadar", 8, -5, 8),
    ("Sahil J.", "O-", "Worli", 27, 1, 3),
    ("Priya L.", "A+", "Andheri", 46, 1, 5),
    ("Rohan N.", "B+", "Matunga", 3, 3, -4),
    ("Aditi P.", "O-", "Mahim", 78, -3, 4),
    ("Sana J.", "AB+", "Kurla", 9, -5, -2),
    ("Kiran M.", "B+", "Powai", 24, 5, 2),
    ("Neha T.", "B-", "Chembur", 17, 7, -3),
    ("Yash S.", "O-", "Colaba", 52, 3, 6),
    ("Tina A.", "A+", "Byculla", None, -5, 8),
    ("Aryan V.", "AB+", "Worli", 26, -5, 4),
    ("Nina T.", "A+", "Matunga", 44, 2, 6),
    ("Sameer K.", "A-", "Mahim", 33, 5, -4),
    ("Dia M.", "A+", "Colaba", 15, -5, -1),
    ("Raj J.", "B-", "Andheri", None, -7, 2),
    ("Meera P.", "B+", "Kurla", 14, 5, 8),
    ("Vijay B.", "A+", "Chembur", 19, 2, 3),
    ("Ruhi F.", "AB+", "Powai", 12, -2, -4),
    ("Rhea G.", "O-", "Byculla", 23, -3, 4),
    ("Adil S.", "A-", "Bandra", 39, -5, 3),
]

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE donors (
    id INTEGER PRIMARY KEY,
    alias TEXT NOT NULL COLLATE NOCASE UNIQUE,
    blood_group TEXT NOT NULL CHECK (blood_group IN ('A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-')),
    area TEXT NOT NULL,
    consent_at INTEGER NOT NULL,
    checked_in_at INTEGER,
    north INTEGER NOT NULL DEFAULT 0,
    east INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE requests (
    id INTEGER PRIMARY KEY,
    donor_id INTEGER NOT NULL REFERENCES donors(id),
    area TEXT NOT NULL,
    hospital TEXT NOT NULL,
    units INTEGER NOT NULL CHECK (units BETWEEN 1 AND 99),
    urgency TEXT NOT NULL CHECK (urgency IN ('Routine', 'Urgent', 'Critical')),
    required_date TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('Pending','Accepted','Declined','Closed','Cancelled','Expired'))
);
CREATE UNIQUE INDEX one_open_request ON requests(donor_id)
    WHERE status IN ('Pending','Accepted');
"""
TRANSITIONS = {"Pending": ("Accepted", "Declined", "Cancelled"),
               "Accepted": ("Closed", "Cancelled")}


class ValidationError(ValueError):
    """A safe message for the browser."""


def haversine(start, end):
    """Great-circle kilometres between two (latitude, longitude) pairs."""
    lat1, lon1 = map(math.radians, start)
    lat2, lon2 = map(math.radians, end)
    a = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2)
    return 6371.0088 * 2 * math.asin(math.sqrt(min(1, a)))


def create_database(now):
    db = sqlite3.connect(":memory:", check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    with db:
        reset_demo(db, now)
    return db


def today(now):
    """One calendar date for Mumbai across local and hosted servers."""
    return datetime.fromtimestamp(now, MUMBAI).date()


def reset_demo(db, now):
    """Restore the fixtures within the current browser's transaction only."""
    db.execute("DELETE FROM requests")
    db.execute("DELETE FROM donors")
    for alias, group, area, age, north, east in SAMPLES:
        db.execute("""INSERT INTO donors
            (alias, blood_group, area, consent_at, checked_in_at, north, east)
            VALUES (?, ?, ?, ?, ?, ?, ?)""",
                   (alias, group, area, now - 86400,
                    None if age is None else now - age * 60, north, east))
    for donor, area, minutes, status, hospital, units, urgency, days in (
            (15, "Andheri", 6, "Pending", HOSPITALS[0], 2, "Urgent", 0),
            (11, "Parel", 9, "Accepted", HOSPITALS[1], 1, "Critical", 0),
            (20, "Chembur", 12, "Pending", HOSPITALS[2], 3, "Routine", 1),
            (23, "Worli", 21, "Closed", HOSPITALS[3], 1, "Urgent", 0)):
        required_date = (today(now) + timedelta(days=days)).isoformat()
        stamp = now - minutes * 60
        db.execute("""INSERT INTO requests
            (donor_id, area, hospital, units, urgency, required_date, created_at, updated_at, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                   (donor, area, hospital, units, urgency, required_date, stamp, stamp, status))


def validate_area(area):
    if not isinstance(area, str) or area not in AREAS:
        raise ValidationError("Choose a Mumbai locality from the list.")


def validate_group(group):
    if group not in GROUPS:
        raise ValidationError("Choose one of the eight blood groups.")


def register(db, payload, now):
    alias = payload.get("alias")
    if not isinstance(alias, str):
        raise ValidationError("Enter a fictional alias.")
    alias = " ".join(alias.split())
    if (not 2 <= len(alias) <= 30 or not alias[0].isalpha()
            or any(not c.isalpha() and c not in " .'-" for c in alias)):
        raise ValidationError("Use a fictional alias of 2–30 letters, without contact details.")
    area, group = payload.get("area"), payload.get("group")
    validate_area(area)
    validate_group(group)
    if payload.get("consent") is not True:
        raise ValidationError("Consent is required to list the donor.")
    try:
        return db.execute("""INSERT INTO donors
            (alias, blood_group, area, consent_at, checked_in_at) VALUES (?,?,?,?,?)""",
                          (alias, group, area, now, now)).lastrowid
    except sqlite3.IntegrityError as exc:
        raise ValidationError("That alias is taken. Try another fictional alias.") from exc


def is_active(stamp, now):
    return stamp is not None and now - WINDOW < stamp <= now


def expire_pending(db, now):
    db.execute("""UPDATE requests SET status='Expired', updated_at=?
                  WHERE status='Pending' AND donor_id IN (
                    SELECT id FROM donors WHERE checked_in_at IS NULL
                    OR checked_in_at <= ? OR checked_in_at > ?
                  )""", (now, now - WINDOW, now))


def set_availability(db, donor_id, action, now):
    if action not in ("pause", "check_in"):
        raise ValidationError("Choose pause or check-in.")
    expire_pending(db, now)
    stamp = now if action == "check_in" else None
    result = db.execute("UPDATE donors SET checked_in_at=? WHERE id=?", (stamp, donor_id))
    if not result.rowcount:
        raise ValidationError("Unknown donor.")
    expire_pending(db, now)


def create_request(db, donor_id, area, now, details=None):
    validate_area(area)
    # Preserve the original donor + area request format for existing clients.
    details = details or {}
    hospital = details.get("hospital", HOSPITALS[0])
    units = details.get("units", 1)
    urgency = details.get("urgency", "Urgent")
    required_date = details.get("required_date", today(now).isoformat())
    if hospital not in HOSPITALS:
        raise ValidationError("Select a fictional hospital from the list.")
    if type(units) is not int or not 1 <= units <= 99:
        raise ValidationError("Enter a whole number of units between 1 and 99.")
    if urgency not in URGENCIES:
        raise ValidationError("Choose an urgency level from the list.")
    try:
        due = date.fromisoformat(required_date)
    except (TypeError, ValueError):
        raise ValidationError("Enter a valid required date.") from None
    if required_date != due.isoformat() or due < today(now):
        raise ValidationError("Choose today or a later date in Mumbai.")
    expire_pending(db, now)
    donor = db.execute("SELECT checked_in_at FROM donors WHERE id=?", (donor_id,)).fetchone()
    if not donor or not is_active(donor["checked_in_at"], now):
        raise ValidationError("This donor is no longer available. Refresh the search.")
    try:
        return db.execute("""INSERT INTO requests
            (donor_id, area, hospital, units, urgency, required_date, created_at, updated_at, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Pending')""",
                          (donor_id, area, hospital, units, urgency, required_date, now, now)).lastrowid
    except sqlite3.IntegrityError as exc:
        raise ValidationError("This donor already has an open simulated request.") from exc


def update_request(db, request_id, status, now):
    expire_pending(db, now)
    row = db.execute("SELECT status FROM requests WHERE id=?", (request_id,)).fetchone()
    if not row or status not in TRANSITIONS.get(row["status"], ()):
        raise ValidationError("That status change is unavailable. Refresh requests.")
    db.execute("UPDATE requests SET status=?, updated_at=? WHERE id=?", (status, now, request_id))


def profile(row, origin, now):
    stamp = row["checked_in_at"]
    active = is_active(stamp, now)
    lat, lon = AREAS[row["area"]]
    point = lat + row["north"] / 1000, lon + row["east"] / 1000
    return {
        "id": row["id"], "alias": row["alias"], "group": row["blood_group"],
        "area": row["area"], "checked": stamp, "expires": stamp + WINDOW if active else None,
        "status": "Available" if active else ("Paused" if stamp is None else "Expired"),
        "distance": haversine(AREAS[origin], point),
    }


def search(db, group, area, scope, now, radius=None):
    validate_area(area)
    if group != "all":
        validate_group(group)
    if scope not in ("area", "city"):
        raise ValidationError("Choose a local or citywide search.")
    if radius is not None and (scope != "city" or type(radius) is not int or radius not in RADII):
        raise ValidationError("Use a 5, 10 or 20 km radius around the selected locality.")
    rows = db.execute("""
        SELECT * FROM donors
        WHERE (? = 'all' OR blood_group = ?)
          AND (? = 'city' OR area = ?)
          AND checked_in_at > ? AND checked_in_at <= ?""",
                      (group, group, scope, area, now - WINDOW, now))
    matches = [profile(row, area, now) for row in rows]
    if radius is not None:
        matches = [p for p in matches if p["distance"] <= radius]
    matches.sort(key=lambda p: (p["distance"], -p["checked"], p["id"]))
    return matches


def dashboard(db, group, area, scope, now, radius=None):
    matches = search(db, group, area, scope, now, radius)
    expire_pending(db, now)
    directory = [profile(row, area, now) for row in db.execute("SELECT * FROM donors ORDER BY id")]
    requests = [dict(row) for row in db.execute("SELECT * FROM requests ORDER BY created_at DESC, id DESC")]
    active = sum(p["status"] == "Available" for p in directory)
    percentage = round(100 * active / len(directory), 1) if directory else 0
    return {"now": now, "groups": GROUPS, "areas": AREAS, "directory": directory,
            "today": today(now).isoformat(), "hospitals": HOSPITALS, "urgencies": URGENCIES,
            "availability_percent": percentage, "radii": RADII,
            "matches": matches, "requests": requests}
