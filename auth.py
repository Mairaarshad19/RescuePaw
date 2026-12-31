"""Accounts and roles. Passwords are stored only as salted PBKDF2 hashes."""
import hashlib, hmac, os
import db

ROLES = {"manager": "Admin (manager)", "vet": "Veterinarian", "staff": "Shelter staff", "customer": "Customer"}
PAGES = {
    "manager": ["Dashboard", "AI chatbot", "Animals", "Rescue requests", "Doctors and records",
                "Medicines", "Adoptions", "ABM simulation", "Accounts"],
    "vet": ["Dashboard", "AI chatbot", "Animals", "Doctors and records", "Medicines"],
    "staff": ["Dashboard", "AI chatbot", "Animals", "Rescue requests", "Adoptions"],
    "customer": ["AI chatbot", "Report a rescue", "Adopt a pet"],
}

def _hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600_000).hex()

def has_manager():
    return bool(db.query("SELECT 1 FROM users WHERE role='manager'"))

def register(username, name, password, role, phone=""):
    username, name = username.strip().lower(), name.strip()
    if role not in ROLES or (role == "manager" and has_manager()):
        raise ValueError("That role cannot be registered.")
    if not username or not name:
        raise ValueError("Enter your name and a username.")
    if len(password) < 8:
        raise ValueError("Use a password with at least 8 characters.")
    if role == "vet" and not phone.strip():
        raise ValueError("Veterinarians need a phone number.")
    if db.query("SELECT 1 FROM users WHERE username=?", (username,)):
        raise ValueError("That username is taken.")
    salt = os.urandom(16)
    approved = int(role in ("customer", "manager"))   # staff and vets wait for the manager
    db.execute("INSERT INTO users(username,name,role,phone,salt,hash,approved) VALUES(?,?,?,?,?,?,?)",
               (username, name, role, phone.strip(), salt.hex(), _hash(password, salt), approved))

def recover_admin(username, password):
    """Sets the one admin login to the values in Streamlit Secrets; only the app owner can edit those."""
    username = username.strip().lower()
    if not username or len(password) < 8:
        return
    rows = db.query("SELECT * FROM users WHERE role='manager'")
    if not rows:
        if not db.query("SELECT 1 FROM users WHERE username=?", (username,)):
            register(username, "Admin", password, "manager")
        return
    admin = rows[0]
    if db.query("SELECT 1 FROM users WHERE username=? AND id!=?", (username, admin["id"])):
        return                      # never take over somebody else's username
    if admin["username"] != username or admin["hash"] != _hash(password, bytes.fromhex(admin["salt"])):
        salt = os.urandom(16)
        db.execute("UPDATE users SET username=?, salt=?, hash=?, approved=1 WHERE id=?",
                   (username, salt.hex(), _hash(password, salt), admin["id"]))

def login(username, password):
    rows = db.query("SELECT * FROM users WHERE username=?", (username.strip().lower(),))
    if not rows or not hmac.compare_digest(rows[0]["hash"], _hash(password, bytes.fromhex(rows[0]["salt"]))):
        raise ValueError("Wrong username or password.")
    if not rows[0]["approved"]:
        raise ValueError("Your account is waiting for the manager's approval.")
    return rows[0]["id"]

def current(user_id):
    """Re-read on every page load, so removing approval takes effect at once."""
    rows = db.query("SELECT id,name,role,phone FROM users WHERE id=? AND approved=1", (user_id,))
    return rows[0] if rows else None

def set_approved(manager, user_id, approved):
    if manager["role"] != "manager":
        raise ValueError("Only the manager can do this.")
    db.execute("UPDATE users SET approved=? WHERE id=? AND role!='manager'", (int(approved), user_id))
    for u in db.query("SELECT * FROM users WHERE id=? AND role='vet'", (user_id,)):
        if db.query("SELECT 1 FROM doctors WHERE user_id=?", (user_id,)):
            db.execute("UPDATE doctors SET available=? WHERE user_id=?", (int(approved), user_id))
        elif approved:
            db.add("doctors", name=u["name"], phone=u["phone"], available=1, user_id=user_id)
