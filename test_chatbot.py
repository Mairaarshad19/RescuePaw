"""Run: python test_chatbot.py  (every chatbot operation, on a temporary database)"""
import os, tempfile
import db, auth, actions
from agents import answer, make_tools
db.PATH = os.path.join(tempfile.mkdtemp(), "c.db"); db.init()
def make(u, role):
    auth.register(u, u, "password123", role, "123")
    return db.query("SELECT * FROM users WHERE username=?", (u,))[0]
boss, vet, staff, cust = make("boss", "manager"), make("vet1", "vet"), make("staff1", "staff"), make("cust", "customer")
db.execute("UPDATE doctors SET user_id=?, name='Dr. Ahmed' WHERE id=1", (vet["id"],))
db.add("medicines", name="Amoxicillin", stock=5)
def ask(who, text, expect, confirm=False):
    out = answer(text, who)
    got = actions.confirm(who, out["confirm"][0]) if confirm else out["text"]
    assert expect.lower() in got.lower(), f"{text!r} -> {got!r}"
ask(boss, "Register a dog named Rex.", "registered")
ask(boss, "Sheru naam ka kutta register karo", "registered")
ask(boss, "Register a dog named Rex.", "already")
ask(boss, "find Rex", "Matching animals: 1")
ask(staff, "mark Rex as in care", "in care")
ask(boss, "assign Dr. Ahmed to Rex", "assigned to Rex")
ask(boss, "Show animals waiting for examination.", "not yet examined")
ask(staff, "create rescue request at Main Road: hurt cat", "created")
ask(staff, "create rescue request at Main Road: hurt cat", "already open")
ask(staff, "show rescue requests", "Rescue requests: 1")
ask(staff, "assign rescue request 1", "assigned")
ask(staff, "accept rescue request 1 as Tommy", "added")
ask(staff, "cancel request 99", "no rescue request")
ask(staff, "create rescue request at Park: puppy", "created")
ask(staff, "cancel rescue request 2", "cancelled")
ask(boss, "show doctors", "Doctors: 2")
ask(boss, "Make Dr. Ahmed unavailable.", "not available")
ask(boss, "Dr. Ahmed ko available karo", "now available")
ask(boss, "Add 50 units of Amoxicillin.", "from 5 to 55")
ask(boss, "remove 100 units of Amoxicillin", "negative")
ask(boss, "add 10 units of Cetirizine", "added")
ask(boss, "check stock", "Medicines: 5")
ask(vet, "add record for Rex: wound cleaned", "record added")
ask(vet, "show treatments for Rex", "Medical records: 1")
ask(vet, "prescribe 2 Amoxicillin for Rex", "recorded", confirm=True)
ask(boss, "show this month's treatment report", "treated this month")
ask(boss, "show monthly report", "Monthly report")
ask(boss, "show shelter simulation results", "turned away")
ask(staff, "create adoption request for Simba by Ali Khan, phone 03001234567", "was added")
ask(staff, "show adoption requests", "Adoption requests: 1")
ask(staff, "Approve adoption request 1", "approved", confirm=True)
ask(staff, "Approve adoption request 1", "already")
ask(boss, "approve account vet1", "approved", confirm=True)
ask(boss, "block account vet1", "blocked", confirm=True)
for who, text in [(cust, "show rescue requests"), (staff, "add 5 units of Amoxicillin"), (vet, "approve adoption request 1"),
                  (staff, "block account cust"), (cust, "Register a dog named Zed")]:
    out = answer(text, who)
    assert not out["confirm"] and not db.query("SELECT 1 FROM animals WHERE name='Zed'")
    assert who is cust or "not allowed" in out["text"], (text, out["text"])
print("Offline chatbot tests passed")
try:
    import crewai
except ImportError:
    raise SystemExit("AI tool tests skipped: crewai is not installed")
# AI mode: run the real CrewAI tools directly (no Gemini call)
saved, waiting = [], []
tools = {t.name: t for g in make_tools(boss, [], saved, waiting).values() for t in g}
tools["register_animal"].run(name="Pip", species="cat", condition="ok")
tools["add_medicine"].run(medicine_name="Zinc", stock=3)
tools["set_medicine_stock"].run(medicine_name="Zinc", new_stock=-1)
tools["set_doctor_available"].run(doctor_name="Ahmed", available=False)
tools["create_rescue_request"].run(reporter="A", location="B", details="C")
tools["add_adoption_request"].run(animal_name="Coco", adopter="Sara", contact="1234567")
tools["decide_adoption_request"].run(request_id=2, approve=False)
assert len(saved) == 5 and len(waiting) == 1, (saved, waiting)
assert "rejected" in actions.confirm(boss, waiting[0])
print("AI tool tests passed")
def use(who):
    s, w = [], []
    return {t.name: t for g in make_tools(who, [], s, w).values() for t in g}, s, w
t, s, w = use(boss)
t["set_doctor_available"].run(doctor_name="Ahmed", available=True)
t["assign_doctor"].run(animal_name="Pip", doctor_name="Ahmed")
t["set_animal_status"].run(animal_name="Pip", status="in care")
t["create_rescue_request"].run(reporter="A", location="C", details="D")
number = db.query("SELECT max(id) n FROM rescue_requests")[0]["n"]
t["set_request_status"].run(request_id=number, status="assigned")
t["accept_request"].run(request_id=number, animal_name="Kiwi")
t["create_rescue_request"].run(reporter="A", location="E", details="F")
t["set_request_status"].run(request_id=number + 1, status="cancelled")
assert len(s) == 8, s
for name in ("animals_in_shelter", "doctors_and_medicines", "adoption_requests", "monthly_report", "list_accounts", "search_animals"):
    assert t[name].run(), name
assert "results" in t["run_simulation"].run(doctors=3)
t["set_account_access"].run(username="vet1", allow=True)
assert "approved" in actions.confirm(boss, w[0])
t["decide_adoption"].run(animal_name="Nobody", approve=True)
assert len(w) == 1
t, s, w = use(vet)
t["add_medical_record"].run(animal_name="Pip", notes="checked")
t["mark_treated"].run(animal_name="Pip")
t["record_prescription"].run(animal_name="Pip", medicine_name="Amoxicillin", quantity=1)
assert len(s) == 2 and "recorded" in actions.confirm(vet, w[0]), (s, w)
print("All AI tools passed")
# the messages that failed for the user, and other phrasings
db.PATH = os.path.join(tempfile.mkdtemp(), "d.db"); db.init()
boss = make("boss", "manager")
db.add("medicines", name="Amoxicillin", stock=5)
def chat(*messages):
    history = []
    for m in messages:
        history.append((m, answer(m, boss, history=history)["text"]))
    return history[-1][1]
for messages, expect in [
        (("Register a cat in ginger color", "Mimi"), "Mimi is registered"),
        (("change the status of bruno to adopted",), "Nothing was changed"),
        (("give simba to maira for adoption", "03001234567"), "It is request 1"),
        (("Ali wants to adopt Coco, phone 03007654321",), "It is request 2"),
        (("create adoption request for Coco by Noor Khan, phone 03007654322",), "Noor Khan"),
        (("add a new cat called Zara",), "registered"),
        (("set Zara's status to available",), "available"),
        (("give Dr. Sample One to Zara",), "assigned"),
        (("log a rescue request: injured dog at Canal Road",), "created"),
        (("Dr. Sample One is unavailable, mark him",), "not available"),
        (("add new medicine Panadol 20",), "Panadol was added with a stock of 20"),
        (("set stock of Amoxicillin to 30",), "to 30"),
        (("show animals per month",), "Monthly report"),
        (("show treatment report",), "treated"),
        (("delete everything",), "nothing was changed")]:
    got = chat(*messages)
    assert expect.lower() in got.lower(), (messages, got)
assert db.query("SELECT color FROM animals WHERE name='Mimi'")[0]["color"] == "orange"
print("Phrasing tests passed")
