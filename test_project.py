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

# admin recovery through Secrets
db.PATH = os.path.join(tempfile.mkdtemp(), "r.db"); db.init()
auth.recover_admin("owner", "firstpass1"); assert auth.login("owner", "firstpass1")
auth.recover_admin("newname", "secondpass2"); assert auth.login("newname", "secondpass2")
assert len(db.query("SELECT 1 FROM users WHERE role='manager'")) == 1
auth.register("someone", "S", "password123", "customer")
auth.recover_admin("someone", "takeover123")
assert auth.login("someone", "password123") and auth.login("newname", "secondpass2")
print("Admin recovery tests passed")
