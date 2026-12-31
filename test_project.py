"""Run: python test_project.py"""
import os, tempfile
import db
from agents import answer, simulate, gather
import auth
from sim import Params, Shelter, experiment

db.PATH = os.path.join(tempfile.mkdtemp(), "t.db"); db.init()
m = Shelter(Params(), 1).run()
assert len(m.animals()) <= m.p.capacity
assert Shelter(Params(), 1).run().results() == m.results()          # reproducible
assert experiment(Params(doctors=1), 3)["avg_wait_h"] > experiment(Params(doctors=4), 3)["avg_wait_h"]
assert all(0 <= experiment(Params(), 2)[k] <= 100 for k in ("doctor_load_pct", "staff_load_pct"))
assert [r["scenario"] for r in simulate("compare 2 and 4 doctors", 2)["rows"]] == ["2 doctors", "4 doctors"]
assert simulate("show animals that need attention") is None
def make(u, role):
    auth.register(u, u, "password123", role, "123")
    return db.query("SELECT * FROM users WHERE username=?", (u,))[0]
boss, vet, cust, other = make("boss", "manager"), make("vet1", "vet"), make("cust", "customer"), make("other", "customer")
try:
    auth.login("vet1", "password123"); raise SystemExit("unapproved login allowed")
except ValueError:
    pass
auth.set_approved(boss, vet["id"], True)
assert auth.login("vet1", "password123") == vet["id"]
assert "Mano" in answer("Show me animals that need medical attention", boss)["text"]
assert "between" in answer("what if 0 doctors", boss)["text"]
assert "access" in answer("compare 2 and 4 doctors", vet)["text"]
assert "Stock" not in answer("show medicine stock", cust)["text"]
db.add("rescue_requests", reporter="cust", location="Secret lane", details="x", status="pending", created="d", user_id=cust["id"])
assert "Secret lane" in answer("status of my requests", cust)["text"]
assert "Secret lane" not in str(answer("status of my requests", other))
for who, topic in [(cust, "medical"), (vet, "adoption"), (cust, "rescue")]:
    try:
        gather(topic, who); raise SystemExit("access control failed")
    except PermissionError:
        pass
try:
    db.prescribe(1, 1, 1, 999); raise SystemExit("stock check failed")
except ValueError:
    pass
assert simulate("how many animals need attention?") is None
import insights
assert all(r["color"] == "black" and r["species"] == "cat" for r in insights.search_animals(**insights.filters_from("koi kali billi hai?")))
assert insights.filters_from("playful dog")["temperament"] == "playful"
assert insights.monthly_report()
assert "available" in answer("show playful dogs for adoption", cust)["text"]
assert "Monthly" in answer("monthly report", boss)["text"]
assert "access" in answer("compare 2 and 4 doctors", cust)["text"] or "help" in answer("compare 2 and 4 doctors", cust)["text"]
import actions
assert "assigned" in answer("Assign Dr. Sample One to Mano", boss)["text"]
assert db.query("SELECT doctor_id FROM animals WHERE name='Mano'")[0]["doctor_id"] == 1
assert "assigned" not in answer("Assign Dr. Sample One to Mano", cust)["text"]
assert "not assigned to you" in answer("mark Mano as treated", vet)["text"]
actions.assign_doctor(boss, "Mano", "vet1")
assert "treated today" in answer("mark Mano as treated", vet)["text"]
assert "request sent" in answer("I want to adopt Simba", cust)["text"]
assert "already" in answer("I want to adopt Simba", cust)["text"]
assert "not available" in answer("I want to adopt Mano", cust)["text"]
assert "not treated yet" in answer("Which animals are treated?", boss)["text"]
assert len(answer("compare 1 and 3 doctors", boss)["data"]["rows"]) == 4
try:
    actions.assign_doctor(cust, "Mano", "vet1"); raise SystemExit("customer assigned a doctor")
except PermissionError:
    pass
ok = lambda q, who, text: text in answer(q, who)["text"] or raise_(q, answer(q, who))
def raise_(q, got):
    raise SystemExit(f"{q}: {got['text']}")
ok("Set Sample dewormer stock to 40", boss, "from 4 to 40")
ok("Set Sample dewormer stock to 40", vet, "not allowed")
ok("Mark Dr. Sample One not available", boss, "not available")
ok("Luna ko available kar do", boss, "now marked as available")
out = answer("Approve the adoption of Simba", boss)
assert db.query("SELECT status FROM animals WHERE name='Simba'")[0]["status"] == "available"     # nothing before Confirm
assert "approved" in actions.confirm(boss, out["confirm"][0])
assert db.query("SELECT status FROM animals WHERE name='Simba'")[0]["status"] == "adopted"
assert not answer("Approve the adoption of Coco", cust)["confirm"]
out = answer("Prescribe 2 Sample vaccine to Luna", vet)
actions.confirm(vet, out["confirm"][0])
assert db.query("SELECT stock FROM medicines WHERE name='Sample vaccine'")[0]["stock"] == 10
assert "blocked" in actions.confirm(boss, answer("Block the vet1 account", boss)["confirm"][0])
auth.set_approved(boss, vet["id"], True)
actions.register_animal(boss, "Zoya", "cat", "healthy", "available")
actions.add_record(vet, "Zoya", "checked")
actions.accept_request(boss, 1, "Lucky")
assert db.query("SELECT status FROM rescue_requests WHERE id=1")[0]["status"] == "completed"
for call in [lambda: actions.register_animal(cust, "X", "cat", "ok"), lambda: actions.set_stock(vet, "Sample vaccine", 1),
             lambda: actions.prescribe(boss, "Luna", "Sample vaccine", 1), lambda: actions.set_account_access(vet, "cust", False)]:
    try:
        call(); raise SystemExit("role check failed")
    except PermissionError:
        pass
print("All tests passed")

# live view: watching the model must not change it, and controls must drive it
import json
from sim import Params, Shelter
from viz import snapshot
watched = Shelter(Params(), 3)
for _ in range(Params().days * 24):
    watched.step(); json.dumps(snapshot(watched))
assert watched.results() == Shelter(Params(), 3).run().results()
from streamlit.testing.v1 import AppTest
at = AppTest.from_string("import viz\nfrom sim import Params\nviz.panel(Params())").run()
press = lambda label: next(b for b in at.button if b.label == label).click().run()
press("Step 1 hour"); assert at.session_state.live_model.hour == 1
press("Resume"); assert at.session_state.live_run == "on"
press("Pause"); assert at.session_state.live_run == "paused"
press("Reset"); assert at.session_state.live_model.hour == 0
press("Start"); assert at.session_state.live_run == "on" and not at.exception
print("Live view tests passed")

# Reports use recorded arrival and treatment dates, not the shelter status.
import insights
from agents import describe, simulate
for row in insights.monthly_report():
    actual = db.query(
        "SELECT SUM(substr(arrived,1,7)=?) arrived, "
        "SUM(substr(treated_on,1,7)=?) treated FROM animals",
        (row["month"], row["month"]))[0]
    adopted = db.query(
        "SELECT COUNT(*) n FROM adoptions WHERE status='approved' AND substr(date,1,7)=?",
        (row["month"],))[0]["n"]
    assert row["arrived"] == actual["arrived"]
    assert row["treated"] == actual["treated"]
    assert row["adopted"] == adopted
treatment_report = insights.treatment_report()
assert treatment_report["treated_count"] == db.query(
    "SELECT COUNT(*) n FROM animals WHERE treated_on IS NOT NULL")[0]["n"]
assert treatment_report["not_treated_count"] == db.query(
    "SELECT COUNT(*) n FROM animals WHERE treated_on IS NULL")[0]["n"]
assert any(r["doctor"] != "not assigned"
           for r in treatment_report["treated"] + treatment_report["not_treated"])

live_count = db.query("SELECT COUNT(*) n FROM animals WHERE status!='adopted'")[0]["n"]
simulation = simulate("simulate current setup", 2, Params(doctors=2, staff=3, capacity=30, arrivals_per_day=8))
assert simulation["live_registered_animals"] == live_count
row = simulation["rows"][0]
assert (row["doctors"], row["staff"], row["capacity"]) == (2, 3, 30)
assert 0 <= row["expected_population"] <= row["capacity"]
assert "simulated, not live animal counts" in describe(simulation)
assert "food, medicine and budget consumption are not modeled" in describe(simulation).lower()
print("Report and simulation verification tests passed")

# Existing adoption tables are migrated without losing rows.
import sqlite3
previous_path = db.PATH
legacy_path = os.path.join(tempfile.mkdtemp(), "legacy.db")
con = sqlite3.connect(legacy_path)
con.executescript("""
CREATE TABLE animals(id INTEGER PRIMARY KEY, name TEXT NOT NULL, species TEXT, condition TEXT,
  status TEXT CHECK(status IN ('needs attention','in care','available','adopted')), arrived TEXT);
CREATE TABLE adoptions(id INTEGER PRIMARY KEY, animal_id INTEGER REFERENCES animals, adopter TEXT NOT NULL,
  contact TEXT, status TEXT CHECK(status IN ('pending','approved','rejected')), date TEXT);
INSERT INTO animals(id,name,species,condition,status,arrived)
  VALUES(42,'Legacy Animal','cat','healthy','available','2026-12-01');
INSERT INTO adoptions(id,animal_id,adopter,contact,status,date)
  VALUES(71,999,'Legacy Adopter','contact','pending','2026-12-02');
""")
con.close()
try:
    db.PATH = legacy_path
    try:
        db.init()
        raise AssertionError("invalid legacy foreign key did not fail migration")
    except sqlite3.IntegrityError:
        pass
    assert db.query("SELECT id,animal_id,adopter,status FROM adoptions WHERE id=71")[0] == {
        "id": 71, "animal_id": 999, "adopter": "Legacy Adopter", "status": "pending"}
    assert not db.query("SELECT 1 FROM sqlite_master WHERE type='table' AND name='adoptions_new'")
    db.execute("UPDATE adoptions SET animal_id=42 WHERE id=71")
    db.init()
    assert db.query("SELECT id,animal_id,adopter,status FROM adoptions WHERE id=71")[0] == {
        "id": 71, "animal_id": 42, "adopter": "Legacy Adopter", "status": "pending"}
    assert "cancelled" in db.query(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='adoptions'")[0]["sql"]
    assert not db.query("SELECT 1 FROM sqlite_master WHERE type='table' AND name='adoptions_new'")
    assert any(fk["table"] == "animals" and fk["from"] == "animal_id"
               for fk in db.query("PRAGMA foreign_key_list(adoptions)"))
    assert not db.query("PRAGMA foreign_key_check")
    assert "cancelled" in actions.cancel_adoption_request(boss, 71)
    assert db.query("SELECT status FROM adoptions WHERE id=71")[0]["status"] == "cancelled"
    schema_version = db.query("PRAGMA schema_version")[0]["schema_version"]
    db.init()
    assert db.query("PRAGMA schema_version")[0]["schema_version"] == schema_version
finally:
    db.PATH = previous_path
print("Adoption migration tests passed")

# admin recovery through Secrets
db.PATH = os.path.join(tempfile.mkdtemp(), "r.db"); db.init()
auth.recover_admin("owner", "firstpass1"); assert auth.login("owner", "firstpass1")
auth.recover_admin("newname", "secondpass2"); assert auth.login("newname", "secondpass2")
assert len(db.query("SELECT 1 FROM users WHERE role='manager'")) == 1
auth.register("someone", "S", "password123", "customer")
auth.recover_admin("someone", "takeover123")
assert auth.login("someone", "password123") and auth.login("newname", "secondpass2")
print("Admin recovery tests passed")
