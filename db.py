"""SQLite layer. All changes go through these functions so input is validated."""
import sqlite3
from datetime import date, timedelta

PATH = "rescuepaw.db"
SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
  role TEXT NOT NULL, phone TEXT, salt TEXT NOT NULL, hash TEXT NOT NULL, approved INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS animals(id INTEGER PRIMARY KEY, name TEXT NOT NULL, species TEXT, condition TEXT,
  status TEXT CHECK(status IN ('needs attention','in care','available','adopted')), arrived TEXT);
CREATE TABLE IF NOT EXISTS rescue_requests(id INTEGER PRIMARY KEY, reporter TEXT NOT NULL, location TEXT NOT NULL,
  details TEXT, status TEXT CHECK(status IN ('pending','assigned','completed','cancelled')), created TEXT);
CREATE TABLE IF NOT EXISTS doctors(id INTEGER PRIMARY KEY, name TEXT NOT NULL, phone TEXT, available INTEGER);
CREATE TABLE IF NOT EXISTS medical_records(id INTEGER PRIMARY KEY, animal_id INTEGER REFERENCES animals,
  doctor_id INTEGER REFERENCES doctors, notes TEXT NOT NULL, date TEXT);
CREATE TABLE IF NOT EXISTS medicines(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, stock INTEGER CHECK(stock>=0));
CREATE TABLE IF NOT EXISTS prescriptions(id INTEGER PRIMARY KEY, animal_id INTEGER REFERENCES animals,
  doctor_id INTEGER NOT NULL REFERENCES doctors, medicine_id INTEGER REFERENCES medicines,
  quantity INTEGER CHECK(quantity>0), date TEXT);
CREATE TABLE IF NOT EXISTS adoptions(id INTEGER PRIMARY KEY, animal_id INTEGER REFERENCES animals,
  adopter TEXT NOT NULL, contact TEXT, status TEXT CHECK(status IN ('pending','approved','rejected','cancelled')), date TEXT);
"""
COLUMNS = {  # added to older databases automatically
    "animals": {"color": "TEXT", "gender": "TEXT", "age": "REAL", "temperament": "TEXT",
                "vaccinated": "INTEGER DEFAULT 0", "doctor_id": "INTEGER", "treated_on": "TEXT"},
    "rescue_requests": {"user_id": "INTEGER", "species": "TEXT", "color": "TEXT", "gender": "TEXT",
                        "age": "REAL", "temperament": "TEXT"},
    "adoptions": {"user_id": "INTEGER"}, "doctors": {"user_id": "INTEGER"},
}

def seed():
    """Fictional sample data spread over six months."""
    colors, moods = ["black", "white", "brown", "orange", "grey"], ["calm", "playful", "shy", "friendly"]
    add("doctors", name="Dr. Sample One", phone="000-0000", available=1)
    add("doctors", name="Dr. Sample Two", phone="000-0001", available=1)
    for i, name in enumerate("Mano Bruno Simba Coco Luna Milo Bella Oreo Tiger Snow Rocky Misty Leo Daisy Max Kitty "
                             "Shadow Ginger Buddy Noor Peanut Lucy Felix Ruby".split()):
        arrived = date.today() - timedelta(days=(i * 23) % 170)
        status = ("needs attention", "in care", "available", "available")[i % 4]
        add("animals", name=name, species=("cat", "dog")[i % 3 == 1], condition="healthy" if i % 4 > 1 else "under treatment",
            status=status, arrived=str(arrived), color=colors[i % 5], gender=("male", "female")[i % 2],
            age=1 + i % 6, temperament=moods[(i // 2) % 4], vaccinated=int(i % 4 > 1),
            **({"doctor_id": 1 + i % 2, "treated_on": str(min(date.today(), arrived + timedelta(days=4)))} if i % 4 else {}))
    for name, stock in [("Sample antibiotic", 20), ("Sample dewormer", 4), ("Sample vaccine", 12)]:
        add("medicines", name=name, stock=stock)

def connect():
    con = sqlite3.connect(PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con

def query(sql, args=()):
    con = connect()
    try:
        return [dict(r) for r in con.execute(sql, args)]
    finally:
        con.close()

def execute(sql, args=()):
    con = connect()
    try:
        with con:
            return con.execute(sql, args).lastrowid
    finally:
        con.close()

def init():
    con = connect()
    try:
        con.executescript(SCHEMA)
        with con:
            con.execute("BEGIN IMMEDIATE")
            for table, columns in COLUMNS.items():
                have = [c["name"] for c in con.execute(f"PRAGMA table_info({table})")]
                for name, kind in columns.items():
                    if name not in have:
                        con.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
            adoption_schema = con.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='adoptions'").fetchone()["sql"]
            if "'cancelled'" not in adoption_schema.lower():
                con.execute("""CREATE TABLE adoptions_new(
                    id INTEGER PRIMARY KEY, animal_id INTEGER REFERENCES animals,
                    adopter TEXT NOT NULL, contact TEXT,
                    status TEXT CHECK(status IN ('pending','approved','rejected','cancelled')),
                    date TEXT, user_id INTEGER)""")
                con.execute("""INSERT INTO adoptions_new(id,animal_id,adopter,contact,status,date,user_id)
                               SELECT id,animal_id,adopter,contact,status,date,user_id FROM adoptions""")
                con.execute("DROP TABLE adoptions")
                con.execute("ALTER TABLE adoptions_new RENAME TO adoptions")
    finally:
        con.close()
    if not query("SELECT 1 FROM animals") and not query("SELECT 1 FROM doctors"):
        seed()

def add(table, **values):
    """Insert a row; blank text is refused."""
    if table not in ("animals", "rescue_requests", "doctors", "medical_records", "medicines", "adoptions"):
        raise ValueError("Unknown table")
    if any(isinstance(v, str) and not v.strip() for v in values.values()):
        raise ValueError("Please fill in every field.")
    return execute(f"INSERT INTO {table}({','.join(values)}) VALUES({','.join('?' * len(values))})",
                   tuple(values.values()))

def set_value(table, column, value, row_id):
    allowed = {("animals", "status"), ("rescue_requests", "status"), ("doctors", "available"),
               ("medicines", "stock"), ("adoptions", "status"), ("animals", "doctor_id"),
               ("animals", "treated_on"), ("animals", "condition")}
    if (table, column) not in allowed:
        raise ValueError("That field cannot be changed.")
    if table == "adoptions" and column == "status":
        if value not in ("approved", "rejected", "cancelled"):
            raise ValueError("An adoption request can only be approved, rejected or cancelled.")
        con = connect()
        try:
            with con:
                row = con.execute("SELECT animal_id,status FROM adoptions WHERE id=?", (row_id,)).fetchone()
                if not row:
                    raise ValueError(f"There is no adoption request number {row_id}.")
                if row["status"] != "pending":
                    raise ValueError(f"Adoption request {row_id} is already {row['status']}.")
                if value == "approved" and not con.execute(
                        "SELECT 1 FROM animals WHERE id=? AND status='available'", (row["animal_id"],)).fetchone():
                    raise ValueError("This animal is no longer available.")
                changed = con.execute(
                    "UPDATE adoptions SET status=? WHERE id=? AND status='pending'", (value, row_id)).rowcount
                if changed != 1:
                    raise ValueError(f"Adoption request {row_id} is no longer pending.")
                if value == "approved":
                    adopted = con.execute(
                        "UPDATE animals SET status='adopted' WHERE id=? AND status='available'",
                        (row["animal_id"],)).rowcount
                    if adopted != 1:
                        raise ValueError("This animal is no longer available.")
        finally:
            con.close()
        return
    execute(f"UPDATE {table} SET {column}=? WHERE id=?", (value, row_id))

def prescribe(animal_id, doctor_id, medicine_id, quantity):
    """Record a vet-approved prescription and reduce stock in one transaction."""
    con = connect()
    try:
        with con:
            done = con.execute("UPDATE medicines SET stock=stock-? WHERE id=? AND stock>=? AND ?>0",
                               (quantity, medicine_id, quantity, quantity)).rowcount
            if not done:
                raise ValueError("Not enough stock.")
            con.execute("INSERT INTO prescriptions(animal_id,doctor_id,medicine_id,quantity,date) VALUES(?,?,?,?,?)",
                        (animal_id, doctor_id, medicine_id, quantity, str(date.today())))
    finally:
        con.close()
