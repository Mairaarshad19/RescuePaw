"""Database changes that both the chatbot and the pages can make. Each one checks the role."""
from datetime import date
import auth
import db
from sim import Params

STATUSES = ("needs attention", "in care", "available")

def _only(user, *roles):
    if user["role"] not in roles:
        raise PermissionError("Your role is not allowed to do that.")

def find_animal(name):
    """name can also be the record number, such as #12, when two animals share a name."""
    name = name.strip()
    column = "id" if name.lstrip("#").isdigit() else "lower(name)"
    rows = db.query(f"SELECT * FROM animals WHERE {column}=? AND status!='adopted'", (name.lstrip("#").lower(),))
    if not rows:
        raise ValueError(f"No animal named {name} is in the shelter.")
    if len(rows) > 1:
        raise ValueError(f"More than one animal is named {name}. Use its number: " + ", ".join(f"#{r['id']}" for r in rows))
    return rows[0]

def find_one(table, name, kind):
    rows = [x for x in db.query(f"SELECT * FROM {table}") if name.strip() and name.strip().lower() in x["name"].lower()]
    exact = [x for x in rows if x["name"].lower() == name.strip().lower()]
    rows = exact or rows
    if len(rows) != 1:
        raise ValueError(f"{'No' if not rows else 'More than one'} {kind} matches '{name}'.")
    return rows[0]

def find_request(number):
    rows = db.query("SELECT * FROM rescue_requests WHERE id=?", (number,))
    if not rows:
        raise ValueError(f"There is no rescue request number {number}.")
    return rows[0]

def own_doctor(user):
    rows = db.query("SELECT * FROM doctors WHERE user_id=?", (user["id"],))
    if not rows:
        raise ValueError("Your account is not linked to a doctor record.")
    return rows[0]

def request_adoption(user, animal, contact=""):
    _only(user, "customer")
    a, contact = find_animal(animal), contact.strip() or (user["phone"] or "")
    if a["status"] != "available":
        raise ValueError(f"{a['name']} is not available for adoption.")
    if not contact:
        raise ValueError(f"Add your phone or email to the message so the shelter can contact you about {a['name']}.")
    if db.query("SELECT 1 FROM adoptions WHERE animal_id=? AND user_id=? AND status='pending'", (a["id"], user["id"])):
        raise ValueError(f"You already have a pending request for {a['name']}.")
    db.add("adoptions", animal_id=a["id"], adopter=user["name"], contact=contact, status="pending",
           date=str(date.today()), user_id=user["id"])
    return f"Adoption request sent for {a['name']}. The shelter will review it."

def report_animal(user, kind, species, location, details, color="", gender="", age=None, temperament=""):
    """kind: 'Rescue a sick or stray animal' or 'Give up my own pet'."""
    _only(user, "customer")
    if not location.strip() or not details.strip():
        raise ValueError("Please give the location and describe the animal.")
    db.add("rescue_requests", reporter=f"{user['name']} {user['phone'] or ''}".strip(), location=location,
           details=f"{kind}: {details.strip()}", status="pending", created=str(date.today()), user_id=user["id"],
           species=species or "other", color=color.strip().lower() or "unknown", gender=gender or "unknown",
           age=age, temperament=temperament or "unknown")
    return f"Request sent: {kind.lower()} at {location}."

def assign_doctor(user, animal, doctor):
    _only(user, "manager")
    a, d = find_animal(animal), find_one("doctors", doctor, "doctor")
    if not d["available"]:
        raise ValueError(f"{d['name']} is not available.")
    db.set_value("animals", "doctor_id", d["id"], a["id"])
    return f"{d['name']} is now assigned to {a['name']}."

def mark_treated(user, animal):
    _only(user, "vet")
    a = find_animal(animal)
    if not db.query("SELECT 1 FROM doctors WHERE id=? AND user_id=?", (a["doctor_id"], user["id"])):
        raise ValueError(f"{a['name']} is not assigned to you.")
    db.set_value("animals", "treated_on", str(date.today()), a["id"])
    return f"{a['name']} is marked as treated today."

def register_animal(user, name, species, condition, status="needs attention", color="", gender="", age=None,
                    temperament="", vaccinated=False):
    _only(user, "manager", "vet", "staff")
    if status not in STATUSES:
        raise ValueError("Status must be one of: " + ", ".join(STATUSES) + ".")
    if species not in ("cat", "dog", "other"):
        raise ValueError("Species must be cat, dog or other.")
    if db.query("SELECT 1 FROM animals WHERE lower(name)=lower(?) AND status!='adopted'", (name.strip(),)):
        raise ValueError(f"An animal named {name} is already in the shelter. Choose another name.")
    if len(db.query("SELECT 1 FROM animals WHERE status!='adopted'")) >= Params().capacity:
        raise ValueError("All kennels are full, so no more animals can be registered.")
    db.add("animals", name=name.strip(), species=species, condition=condition, status=status, arrived=str(date.today()),
           color=color.strip().lower() or "unknown", gender=gender or "unknown", age=age,
           temperament=temperament or "unknown", vaccinated=int(vaccinated))
    return f"{name.strip()} is registered in the shelter."

def set_animal_status(user, animal, status):
    _only(user, "manager", "vet", "staff")
    if status not in STATUSES:
        raise ValueError("Status must be one of: " + ", ".join(STATUSES) + ". Adoption goes through an adoption request.")
    a = find_animal(animal)
    db.set_value("animals", "status", status, a["id"])
    return f"{a['name']} is now marked as {status}."

def create_request(user, reporter, location, details):
    _only(user, "manager", "staff")
    if db.query("SELECT 1 FROM rescue_requests WHERE location=? AND details=? AND status IN ('pending','assigned')", (location, details)):
        raise ValueError("That rescue request is already open.")
    db.add("rescue_requests", reporter=reporter, location=location, details=details, status="pending", created=str(date.today()))
    return f"Rescue request created for {location}."

def set_request_status(user, number, status):
    _only(user, "manager", "staff")
    if status not in ("pending", "assigned", "cancelled"):
        raise ValueError("Status must be pending, assigned or cancelled. A request is completed by accepting the animal.")
    request = find_request(number)
    if request["status"] == "completed":
        raise ValueError(f"Request {number} is already completed.")
    db.set_value("rescue_requests", "status", status, number)
    return f"Request {number} ({request['location']}) is now {status}."

def accept_request(user, number, name):
    _only(user, "manager", "staff")
    q = find_request(number)
    if q["status"] not in ("pending", "assigned"):
        raise ValueError(f"Request {number} is already {q['status']}.")
    register_animal(user, name, q["species"] or "other", q["details"] or "not recorded", "needs attention",
                    q["color"] or "", q["gender"] or "", q["age"], q["temperament"] or "")
    db.set_value("rescue_requests", "status", "completed", number)
    return f"{name.strip()} was added to the shelter from request {number}."

def set_doctor_available(user, doctor, available):
    _only(user, "manager")
    d = find_one("doctors", doctor, "doctor")
    db.set_value("doctors", "available", int(available), d["id"])
    return f"{d['name']} is now {'available' if available else 'not available'}."

def add_medicine(user, name, stock):
    _only(user, "manager")
    if stock < 0:
        raise ValueError("Stock cannot be negative.")
    if db.query("SELECT 1 FROM medicines WHERE lower(name)=lower(?)", (name.strip(),)):
        raise ValueError(f"{name} already exists. Change its stock instead.")
    db.add("medicines", name=name.strip(), stock=int(stock))
    return f"{name.strip()} was added with a stock of {int(stock)}."

def set_stock(user, medicine, stock):
    _only(user, "manager")
    if stock < 0:
        raise ValueError("Stock cannot be negative.")
    m = find_one("medicines", medicine, "medicine")
    db.set_value("medicines", "stock", int(stock), m["id"])
    return f"Stock of {m['name']} changed from {m['stock']} to {int(stock)}."

def add_record(user, animal, notes):
    _only(user, "vet")
    a, d = find_animal(animal), own_doctor(user)
    db.add("medical_records", animal_id=a["id"], doctor_id=d["id"], notes=notes, date=str(date.today()))
    return f"Medical record added for {a['name']}."

def create_adoption(user, animal, adopter, contact):
    """A walk-in adopter, entered by staff."""
    _only(user, "manager", "staff")
    a = find_animal(animal)
    if a["status"] != "available":
        raise ValueError(f"{a['name']} is not available for adoption.")
    if db.query("SELECT 1 FROM adoptions WHERE animal_id=? AND lower(adopter)=lower(?) AND status='pending'", (a["id"], adopter)):
        raise ValueError(f"{adopter} already has a pending request for {a['name']}.")
    db.add("adoptions", animal_id=a["id"], adopter=adopter, contact=contact, status="pending", date=str(date.today()))
    return f"Adoption request for {a['name']} by {adopter} was added."

# The next three are hard to undo, so the chatbot only prepares them (dry=True) and the user presses Confirm.

def prescribe(user, animal, medicine, quantity, dry=False):
    _only(user, "vet")
    a, m, d = find_animal(animal), find_one("medicines", medicine, "medicine"), own_doctor(user)
    if not 0 < quantity <= m["stock"]:
        raise ValueError(f"Quantity must be between 1 and {m['stock']}, the stock of {m['name']}.")
    if dry:
        return f"Record your prescription of {int(quantity)} {m['name']} for {a['name']}"
    db.prescribe(a["id"], d["id"], m["id"], int(quantity))
    return f"Prescription recorded: {int(quantity)} {m['name']} for {a['name']}."

def decide_adoption(user, animal, decision, adopter="", dry=False):
    _only(user, "manager", "staff")
    if decision not in ("approved", "rejected"):
        raise ValueError("The decision must be approved or rejected.")
    a = find_animal(animal)
    rows = [x for x in db.query("SELECT * FROM adoptions WHERE animal_id=? AND status='pending'", (a["id"],))
            if adopter.strip().lower() in x["adopter"].lower()]
    if not rows:
        raise ValueError(f"There is no pending adoption request for {a['name']}.")
    if len(rows) > 1:
        raise ValueError(f"Several people asked for {a['name']}: {', '.join(x['adopter'] for x in rows)}. Name one.")
    if dry:
        return f"{'Approve' if decision == 'approved' else 'Reject'} the adoption of {a['name']} by {rows[0]['adopter']}"
    db.set_value("adoptions", "status", decision, rows[0]["id"])
    return f"The adoption of {a['name']} by {rows[0]['adopter']} is {decision}."

def set_account_access(user, account, allow, dry=False):
    _only(user, "manager")
    rows = [u for u in db.query("SELECT * FROM users WHERE role!='manager'") if account.strip().lower() in (u["username"], u["name"].lower())]
    if len(rows) != 1:
        raise ValueError(f"{'No' if not rows else 'More than one'} account matches '{account}'. Use the username.")
    who = f"{rows[0]['name']} ({auth.ROLES[rows[0]['role']]})"
    if dry:
        return f"{'Approve' if allow else 'Block'} the account of {who}"
    auth.set_approved(user, rows[0]["id"], allow)
    return f"The account of {who} is {'approved' if allow else 'blocked'}."

def decide_request(user, number, decision, dry=False):
    _only(user, "manager", "staff")
    rows = db.query("SELECT a.*, n.name animal FROM adoptions a JOIN animals n ON n.id=a.animal_id WHERE a.id=?", (number,))
    if not rows:
        raise ValueError(f"There is no adoption request number {number}.")
    r = rows[0]
    if r["status"] != "pending" or decision not in ("approved", "rejected"):
        raise ValueError(f"Adoption request {number} is already {r['status']}.")
    what = f"adoption request {number} ({r['animal']} by {r['adopter']})"
    if dry:
        return f"{'Approve' if decision == 'approved' else 'Reject'} {what}"
    db.set_value("adoptions", "status", decision, number)
    return f"The {what} is {decision}."

CONFIRM = {f.__name__: f for f in (prescribe, decide_adoption, decide_request, set_account_access)}

def prepare(user, action, *args):
    """Check a hard-to-undo action and describe it, without doing it."""
    return {"action": action, "args": args, "text": CONFIRM[action](user, *args, dry=True)}

def confirm(user, item):
    return CONFIRM[item["action"]](user, *item["args"])
