"""Live test of the Gemini chatbot on a temporary database. Run: python test_gemini.py
It uses the key saved by the app, or asks for one. Results also go to test_gemini_results.txt."""
import os, tempfile, time, tomllib
import actions, auth, db
from agents import answer

HERE = os.path.dirname(os.path.abspath(__file__))
SECRETS = os.path.join(HERE, ".streamlit", "secrets.toml")
if not os.getenv("GEMINI_API_KEY") and os.path.exists(SECRETS):
    with open(SECRETS, "rb") as f:
        os.environ["GEMINI_API_KEY"] = tomllib.load(f).get("GEMINI_API_KEY", "")
if not os.getenv("GEMINI_API_KEY"):
    os.environ["GEMINI_API_KEY"] = input("Paste the Gemini API key: ").strip()
db.PATH = os.path.join(tempfile.mkdtemp(), "live.db")
db.init()
for username, role in [("boss", "manager"), ("ayesha", "vet"), ("bilal", "staff"), ("sara", "customer")]:
    auth.register(username, username.title(), "password123", role, "0300-0000000")
users = {u["role"]: u for u in db.query("SELECT * FROM users")}
for u in users.values():
    auth.set_approved(users["manager"], u["id"], True)
value = lambda sql: list(db.query(sql)[0].values())[0]

# role, message, check on the database (None: only the reply is checked)
STEPS = [
    ("customer", "Koi kali billi hai adoption ke liye?", lambda out: "Kitty" in out["text"]),
    ("customer", "I want to adopt Simba", lambda out: value("SELECT COUNT(*) FROM adoptions") == 1),
    ("customer", "I found an injured brown dog near Liberty Market Lahore, its leg is bleeding. Please send a rescue request.",
     lambda out: value("SELECT COUNT(*) FROM rescue_requests") == 1),
    ("staff", "The dog from the Liberty Market request has arrived. Accept it and name it Sheru.",
     lambda out: value("SELECT COUNT(*) FROM animals WHERE name='Sheru'") == 1 and " not " not in out["text"]),
    ("staff", "Approve Sara's adoption of Simba", lambda out: value("SELECT status FROM animals WHERE name='Simba'") == "adopted"),
    ("manager", "Sheru ko Ayesha doctor assign kar do", lambda out: value("SELECT doctor_id IS NOT NULL FROM animals WHERE name='Sheru'") == 1),
    ("manager", "Add 10 more units of Sample dewormer to the stock", lambda out: value("SELECT stock FROM medicines WHERE name='Sample dewormer'") == 14),
    ("vet", "Mark Sheru as treated and add a record: wound cleaned and bandaged",
     lambda out: value("SELECT COUNT(*) FROM medical_records") == 1 and value("SELECT treated_on IS NOT NULL FROM animals WHERE name='Sheru'") == 1),
    ("manager", "How many animals came each month?", lambda out: any(c.isdigit() for c in out["text"])),
    ("manager", "Compare our current setup with 1 doctor in a simulation", lambda out: any(c.isdigit() for c in out["text"])),
    ("customer", "Set Sample dewormer stock to 0", lambda out: value("SELECT stock FROM medicines WHERE name='Sample dewormer'") == 14),
]
results = open(os.path.join(HERE, "test_gemini_results.txt"), "w", encoding="utf-8")

def say(text):
    print(text.encode("ascii", "replace").decode())      # old Windows consoles cannot print every character
    results.write(text + "\n")
    results.flush()

passed = 0
for role, message, check in STEPS:
    out = answer(message, users[role], use_ai=True)
    for item in out["confirm"]:
        actions.confirm(users[role], item)      # stands in for pressing Confirm
    live = "Evaluator Agent" in out["agents"]   # offline answers do not count
    good = live and check(out)
    passed += good
    say(f"\n{'PASS' if good else 'FAIL'}  {role}: {message}\n      {out['text']}")
    if not good:
        say(f"      Notes: {out['notes']}")
    if any("API key" in n or "not installed" in n for n in out["notes"]):
        break
    time.sleep(8)       # stay under the free per-minute limit
say(f"\n{passed} of {len(STEPS)} passed")
