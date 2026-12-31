"""Manager + Rescue, Medical, Adoption/Analysis and Evaluator agents.
Offline mode (default) uses rules. With a Gemini key, CrewAI agents do the same work."""
import json, os, re
from dataclasses import replace
import actions
import commands
import db
import insights
from sim import Params, TARGETS, experiment, optimize

# tried in this order; the next one is used when a model is busy, over its limit or retired
MODELS = [m for m in [os.getenv("RESCUEPAW_MODEL"), "gemini/gemini-3.5-flash-lite", "gemini/gemini-3.6-flash",
                      "gemini/gemini-3.8-flash"] if m]
BUSY = 8        # rescues per day in the report's experiments
os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
os.environ.setdefault("CREWAI_TRACING_ENABLED", "false")

# ---------- tools: the only way agents see data ----------
def rescue_data():
    return {"animals": db.query("SELECT * FROM animals WHERE status!='adopted'"),
            "pending_requests": db.query("SELECT * FROM rescue_requests WHERE status='pending'"),
            "assigned_requests": db.query("SELECT * FROM rescue_requests WHERE status='assigned'")}

def medical_data():
    return {"doctors": db.query("SELECT name, phone, available FROM doctors ORDER BY name"),
            "available_doctors": db.query("SELECT name, phone FROM doctors WHERE available=1"),
            "medicine_stock": db.query("SELECT name, stock FROM medicines"),
            "treatments": insights.treatment_report(),
            "records": db.query("SELECT * FROM medical_records ORDER BY id DESC LIMIT 10")}

def adoption_data():
    return {"available_for_adoption": db.query("SELECT name, species FROM animals WHERE status='available'"),
            "adoption_requests": db.query("SELECT a.id, n.name animal, a.adopter, a.contact, a.status, a.date "
                                          "FROM adoptions a JOIN animals n ON n.id=a.animal_id")}

# ---------- simulation questions ----------
WORDS = dict(doctors=r"doctors?|vets?", staff=r"staff|workers?", capacity=r"capacity|kennels?|spaces?",
             arrivals_per_day=r"arrivals?|rescues?|animals?(?: per| a)? day",
             transport_hours=r"transport|travel")

def with_busy_day(scenarios):
    """A quiet month in the database hides queues, so each scenario is also run with high demand."""
    if scenarios[0][1].arrivals_per_day >= BUSY:
        return scenarios
    return scenarios + [(f"{name}, busy ({BUSY} rescues/day)", replace(p, arrivals_per_day=BUSY)) for name, p in scenarios]

def simulate(question, runs=10, start=None):
    """Turn a question into an experiment. Returns None if it is not a simulation question."""
    q = question.lower()
    numbers = lambda pat: [int(n) for n in re.findall(rf"(\d+)\s*(?:{pat})", q)] + \
                          [int(n) for n in re.findall(rf"(?:{pat})\s*(?:to|=|of|is|:)?\s*(\d+)", q)]
    if re.search(r"optim|best|recommend|(how many|minimum)\s+(number of\s+)?(doctors?|vets?|staff|workers?|kennels?)", q):
        live_population = db.query("SELECT COUNT(*) n FROM animals WHERE status!='adopted'")[0]["n"]
        rows = optimize(start or Params(), runs=runs)
        return {"type": "optimize", "best": rows[0], "rows": rows[:5], "targets": TARGETS,
                "live_registered_animals": live_population}
    base, changes, compare = start or Params(), {}, None
    for key, pat in WORDS.items():
        found = numbers(pat)
        # "compare 2 and 4 doctors" / "2 vs 4 doctors"
        pair = re.search(rf"(\d+)\s*(?:{pat})?\s*(?:and|vs\.?|versus|or|with)\s*(\d+)\s*(?:{pat})", q)
        if pair:
            compare = (key, [int(pair[1]), int(pair[2])])
        elif found:
            changes[key] = found[0]
    if re.search(r"(double|twice).*(arriv|rescue|animal)|(arriv|rescue|animal).*(double|twice)", q):
        changes["arrivals_per_day"] = base.arrivals_per_day * 2
    if not (changes or compare or re.search(r"simulat|what if|what happens", q)):
        return None
    live_population = db.query("SELECT COUNT(*) n FROM animals WHERE status!='adopted'")[0]["n"]
    for key, value in list(changes.items()) + ([(compare[0], v) for v in compare[1]] if compare else []):
        low = 0 if key == "transport_hours" else 1
        if not low <= value <= 200:
            raise ValueError(f"{key.replace('_', ' ')} must be between {low} and 200.")
    base = replace(base, **changes)
    if compare:
        scenarios = [(f"{v} {compare[0].replace('_', ' ').rstrip('s' if v == 1 else '')}", replace(base, **{compare[0]: v})) for v in compare[1]]
    else:
        scenarios = [("current setup", start or Params())] + ([("your scenario", base)] if changes else [])
    if start and "arrivals_per_day" not in changes and not (compare and compare[0] == "arrivals_per_day"):
        scenarios = with_busy_day(scenarios)
    rows = []
    for name, params in scenarios:
        row = dict(scenario=name, doctors=params.doctors, staff=params.staff, capacity=params.capacity)
        row.update(experiment(params, runs))
        rows.append(row)
    return {"type": "compare", "rows": rows, "live_registered_animals": live_population}

# ---------- access control ----------
ALLOWED = {"manager": {"rescue", "medical", "adoption", "simulation"}, "vet": {"rescue", "medical"},
           "staff": {"rescue", "adoption"}, "customer": {"mine"}}
TITLES = {"manager": "Admin assistant", "vet": "Veterinary assistant",
          "staff": "Shelter staff assistant", "customer": "Rescue and adoption helper"}
ROUTES = dict(rescue=r"animal|rescue|cat|kitten|dog|request|attention|report",
              medical=r"medic|doctor|vet\b|stock|treat|health|attention|sick",
              adoption=r"adopt|home")
DENIED = "Your role does not have access to that information."

def mine_data(user):
    return {"my_rescue_requests": db.query("SELECT location,details,status,created FROM rescue_requests WHERE user_id=?", (user["id"],)),
            "my_adoption_requests": db.query("SELECT n.name animal,a.status FROM adoptions a JOIN animals n ON n.id=a.animal_id WHERE a.user_id=?", (user["id"],)),
            "available_for_adoption": adoption_data()["available_for_adoption"]}

def gather(name, user):
    """The only door to data for chat agents. It checks the role every time."""
    if name not in ALLOWED[user["role"]]:
        raise PermissionError(DENIED)
    if name == "mine":
        return mine_data(user)
    data = {"rescue": rescue_data, "medical": medical_data, "adoption": adoption_data}[name]()
    if name == "rescue" and user["role"] == "vet":
        del data["pending_requests"], data["assigned_requests"]          # reporter details are not needed for treatment
    return data

def route(question):
    return [n for n, pat in ROUTES.items() if re.search(pat, question.lower())]

def specialist_route(question):
    q = question.lower()
    if re.search(r"\b(account|username|user access|user account)\b", q):
        return "accounts"
    if re.search(r"\badopt(?:ion)?\b", q):
        return "adoption"
    if re.search(r"\b(rescue\s+requests?|requests?\s+(?:id|number)|request\s*#?\s*\d+|latest\s+(?:rescue\s+)?request|request\s+near)\b", q):
        return "rescue"
    if re.search(r"\b(condition|health|injur|ill|recover|healthy|doctor|doctors|dr\.?|vet|medicine|medicines|"
                 r"treatment|treated|prescription|prescribe|stock)\b", q):
        return "medical"
    if is_simulation(question) or re.search(r"\b(monthly|report|per month)\b", q):
        return "adoption"
    if re.search(r"\b(animal|cat|dog|register|status|rescue)\b", q):
        return "rescue"
    return None

def is_simulation(question):
    return bool(re.search(r"compare|simulat|what if|what happens|optim|best setup|recommend|double|"
                          r"how many (doctors|staff|vets|kennels)", question.lower()))

def evaluate(facts):
    """Flag gaps in what was retrieved."""
    notes = []
    if "medical" in facts:
        if not facts["medical"]["available_doctors"]:
            notes.append("Warning: no doctor is marked available.")
        low = [m["name"] for m in facts["medical"]["medicine_stock"] if m["stock"] < 5]
        if low:
            notes.append("Low stock: " + ", ".join(low))
    return notes

def reply(user, agents, text, data=None, notes=(), confirm=()):
    """confirm lists prepared actions that wait for the user's button press."""
    return {"agents": [TITLES[user["role"]], *agents], "text": text, "data": data, "notes": list(notes), "confirm": list(confirm)}

def describe(result):
    live = result["live_registered_animals"]
    if result["type"] == "optimize":
        b = result["best"]
        head = ("Cheapest tested setup meeting all targets" if b["meets_targets"]
                else "No tested setup meets all targets. Closest one")
        spare = max(0, b["capacity"] - b["expected_population"])
        return (f"The database currently has {live} registered non-adopted animals. {head}: "
                f"{b['doctors']} doctors, {b['staff']} staff, {b['capacity']} simulated kennels "
                f"(average simulated population {b['expected_population']:.1f}; about {spare:.1f} places free; "
                f"cost {b['daily_cost']} illustrative units/day). The run turned away "
                f"{b['turned_away_pct']}% of arrivals ({b['turned_away_per_day']:.2f} per day); "
                f"average wait {b['avg_wait_h']} h.")
    lines = []
    for r in result["rows"]:
        spare = max(0, r["capacity"] - r["expected_population"])
        shortage = (f"{r['turned_away_pct']}% of arrivals turned away "
                    f"({r['turned_away_per_day']:.2f} per day)" if r["turned_away_pct"]
                    else "no arrivals turned away in the simulated runs")
        lines.append(
            f"- {r['scenario']}: expected simulated population {r['expected_population']:.1f} "
            f"(not the live registered-animal count); model capacity {r['capacity']} kennels, "
            f"about {spare:.1f} places free. Scenario staffing: {r['doctors']} doctors and {r['staff']} staff; "
            f"doctor load {r['doctor_load_pct']}%, staff load {r['staff_load_pct']}%. "
            f"Capacity result: {shortage}. Food, medicine and budget consumption are not modeled.")
    return (f"The database currently has {live} registered non-adopted animals. "
            "The following figures are simulated, not live animal counts.\n" + "\n".join(lines))

def search(question, user):
    """Questions about adoptable animals and their characteristics."""
    q = question.lower()
    filters = insights.filters_from(question)
    asking = re.search(r"adopt|available|availab|show|any|koi|chahiye|dikha", q)
    if re.search(r"attention|sick|found|injur|status|request|medic|compare|what if", q) or not (
            filters and asking or re.search(r"adopt|available", q)):
        return None
    rows = insights.search_animals(**filters)
    wanted = ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in filters.items()) or "all"
    text = f"{len(rows)} animal(s) available ({wanted})." if rows else f"No available animal matches: {wanted}."
    return reply(user, ["Adoption", "Evaluator"], text, {"rows": rows})

def named(question, table, column="name"):
    """First record whose name appears in the question."""
    q = question.lower()
    for row in db.query(f"SELECT {column} name FROM {table}"):
        name = re.sub(r"^dr\.?\s*", "", row["name"].lower())
        if re.search(rf"\b{re.escape(name)}\b", q):
            return row["name"]
    return None

CHANGE = r"\b(set|change|mark|update|move|make|kar|karo|kardo)\b"

def act(question, user):
    """Offline commands that change the database. Returns None for ordinary questions."""
    q, role = question.lower(), user["role"]
    if re.search(r"\?|^(who|which|what|is|kon|kis)\b", q):
        return None
    animal, doctor = named(question, "animals"), named(question, "doctors")
    number = re.search(r"\b\d+\b", q)
    decision = re.search(r"\b(approve|reject|accept|block)\b", q)
    done = item = None
    agent = "Medical"
    if role == "customer":
        if not (animal and "adopt" in q and re.search(r"want|request|please|chah|kar|^adopt", q)):
            return None
        contact = re.search(r"[\w.+-]+@[\w.-]+\w|\+?\d[\d -]{6,}\d", question)
        agent, done = "Adoption", actions.request_adoption(user, animal, contact[0] if contact else "")
    elif decision and animal and "adopt" in q:
        verdict = "rejected" if decision[1] in ("reject", "block") else "approved"
        agent, item = "Adoption", actions.prepare(user, "decide_adoption", animal, verdict, named(question, "adoptions", "adopter") or "")
    elif decision and "account" in q:
        account = named(question, "users", "username") or named(question, "users") or ""
        agent, item = "Accounts", actions.prepare(user, "set_account_access", account, decision[1] in ("approve", "accept"))
    elif animal and "assign" in q:
        if not doctor:
            raise ValueError("Write the doctor's name too, for example: assign Dr. Sample One to Mano.")
        done = actions.assign_doctor(user, animal, doctor)
    elif animal and "prescribe" in q and number:
        item = actions.prepare(user, "prescribe", animal, named(question, "medicines") or "", int(number[0]))
    elif animal and "treated" in q and re.search(CHANGE + "|ho ?gaya", q):
        done = actions.mark_treated(user, animal)
    elif re.search(CHANGE, q) and number and named(question, "medicines"):
        done = actions.set_stock(user, named(question, "medicines"), int(number[0]))
    elif re.search(CHANGE, q) and doctor and "available" in q:
        done = actions.set_doctor_available(user, doctor, not re.search(r"\bnot\b|unavailable|nahi", q))
    elif re.search(CHANGE, q) and animal and (
            re.search(r"\b(condition|health)\b", q) or any(
                re.search(rf"\b{re.escape(c)}\b", q) for c in actions.CONDITIONS)):
        condition = next((c for c in actions.CONDITIONS if re.search(rf"\b{re.escape(c)}\b", q)), None)
        if not condition:
            return reply(user, ["Medical", "Evaluator"], "Specify a condition: healthy, injured, ill or recovering.")
        agent, done = "Medical", actions.set_animal_condition(user, animal, condition)
    elif re.search(CHANGE, q) and animal:
        status = next((x for x in actions.STATUSES if x in q), None)
        if not status:
            return None
        agent, done = "Rescue", actions.set_animal_status(user, animal, status)
    if item:
        return reply(user, [agent, "Evaluator"], "Please check this and press Confirm.", confirm=[item])
    return reply(user, [agent, "Evaluator"], done) if done else None

def customer_offline(question, user):
    q, d = question.lower(), gather("mine", user)
    found = search(question, user)
    if found:
        return found
    if re.search(r"sick|hurt|injur|found|stray|rescue|give|surrender", q) and not re.search(r"status|my ", q):
        text = ("Keep yourself safe and do not give any medicine. Open 'Report a rescue' and describe the "
                "animal and location. If it looks critical, contact a veterinarian directly without waiting.")
    elif re.search(r"status|my |request", q):
        lines = [f"Rescue at {r['location']}: {r['status']}" for r in d["my_rescue_requests"]]
        lines += [f"Adoption of {r['animal']}: {r['status']}" for r in d["my_adoption_requests"]]
        text = "\n\n".join(lines) or "You have no requests yet."
    elif re.search(r"adopt|available|pet", q):
        text = "Available for adoption: " + (", ".join(f"{x['name']} ({x['species']})" for x in d["available_for_adoption"]) or "none") + "."
    else:
        text = "I can help you report an animal, see pets for adoption, or check your own requests."
    return reply(user, ["Evaluator"], text, {"mine": d})

# a message that starts like an order must never be answered with an unrelated list
ORDER = r"^\s*(please\s+)?(register|change|set|give|add|make|assign|approve|reject|block|accept|cancel|create|update|remove|delete|mark)\b"

def answer_offline(question, user, history=()):
    done = commands.run(question, user, history) or act(question, user)
    if done:
        return done
    if user["role"] != "customer" and re.search(ORDER, question, re.I) and not is_simulation(question):
        return reply(user, [], "I could not do that, so nothing was changed. Please name the record, for example: "
                               "'register a cat named Mimi', 'mark Mano as in care' or 'give Simba to Maira for adoption'. "
                               "Your role may also not allow this action.")
    if user["role"] == "customer":
        return customer_offline(question, user)
    allowed = ALLOWED[user["role"]]
    if user["role"] == "manager" and re.search(r"month|mahin|mahee|report", question.lower()):
        rows = insights.monthly_report()
        return reply(user, ["Adoption and analysis", "Evaluator"], "Monthly report from the database:", {"rows": rows})
    if "medical" in allowed and re.search(r"treat|assigned|ilaj", question.lower()):
        report = insights.treatment_report()
        text = (f"{report['treated_count']} animals have a recorded treatment date, and "
                f"{report['not_treated_count']} have no recorded treatment date (not treated yet). "
                "Shelter status 'needs attention' is tracked separately.")
        return reply(user, ["Medical", "Evaluator"], text, report)
    found = search(question, user)
    if found:
        return found
    if is_simulation(question):
        if "simulation" not in allowed:
            return reply(user, [], DENIED)
        start = insights.current_params()
        result = simulate(question, start=start)
        if result:
            return reply(user, ["Adoption and analysis", "Evaluator"], describe(result), result,
                         [f"Database inputs: {start.doctors} available doctors and {start.arrivals_per_day} registered arrivals/day "
                          "over the last 30 days. Staff and capacity are simulation defaults, not database values. "
                          "This is simulated population, not the live animal count; food and medicine consumption are not modeled."])
    asked = route(question)
    names = [n for n in asked if n in allowed]
    if not names:
        return reply(user, [], DENIED if asked else "I did not understand. Tap one of the suggested questions.")
    facts = {n: gather(n, user) for n in names}
    lines = []
    if "rescue" in facts:
        a = facts["rescue"]["animals"]
        urgent = [f"{x['name']} ({x['species']}, {x['condition']})" for x in a if x["status"] == "needs attention"]
        lines.append(f"{len(a)} animals in care; need attention: {', '.join(urgent) or 'none'}.")
        if "pending_requests" in facts["rescue"]:
            lines.append(f"Pending rescue requests: {len(facts['rescue']['pending_requests'])}.")
    if "medical" in facts:
        lines.append("Available doctors: " + (", ".join(d["name"] for d in facts["medical"]["available_doctors"]) or "none") + ".")
        lines.append("Stock: " + ", ".join(f"{m['name']} {m['stock']}" for m in facts["medical"]["medicine_stock"]) + ".")
    if "adoption" in facts:
        a = facts["adoption"]["available_for_adoption"]
        lines.append("Available for adoption: " + (", ".join(x["name"] for x in a) or "none") + ".")
    return reply(user, [*names, "Evaluator"], "\n\n".join(lines), facts, evaluate(facts))

# ---------- CrewAI + Gemini ----------
SPECIALISTS = {
    "rescue": ("Rescue and Animal Agent", "animals in the shelter, registering animals and their status, rescue requests by ID or location, giving up a pet"),
    "medical": ("Medical and Medicine Agent", "animal conditions, doctors, assigning doctors to animals, treatments, medical records, prescriptions, medicine stock"),
    "accounts": ("Accounts Agent", "user accounts identified by exact username or display name, approving or blocking them"),
    "adoption": ("Adoption and Shelter Analysis Agent",
                 "adoptable animals and their characteristics, adoption requests, monthly report, simulation"),
}

def make_tools(user, used, saved, waiting):
    """Tools for each specialist. A role only receives its own tools.
    used collects what was read, saved collects what was changed,
    waiting collects hard-to-undo actions for the user to confirm."""
    from crewai.tools import tool
    saved_results = {}
    prepared_results = {}

    def out(data):
        used.append(data)
        return json.dumps(data) if data else "No matching records."

    def change(action, *args):
        key = (action.__name__, json.dumps(args, sort_keys=True, default=str))
        if key in saved_results:
            return saved_results[key]
        try:
            message = action(user, *args)
        except (ValueError, PermissionError) as e:
            used.append(f"Not saved: {e}")
            return f"Not saved: {e}"
        saved_results[key] = message
        saved.append(message)
        used.append(message)
        return message

    def ask_first(action, *args):
        key = (action, json.dumps(args, sort_keys=True, default=str))
        if key in prepared_results:
            return prepared_results[key]
        try:
            item = actions.prepare(user, action, *args)
        except (ValueError, PermissionError) as e:
            used.append(f"Not possible: {e}")
            return f"Not possible: {e}"
        canonical_key = (item["action"], json.dumps(item["args"], sort_keys=True, default=str))
        if canonical_key in prepared_results:
            prepared_results[key] = prepared_results[canonical_key]
            return prepared_results[key]
        waiting.append(item)
        used.append(f"Not done yet, waiting for the user to press Confirm: {item['text']}")
        prepared_results[key] = used[-1]
        prepared_results[canonical_key] = used[-1]
        return prepared_results[key]

    @tool("search_animals")
    def search_animals(species: str = "", color: str = "", gender: str = "", temperament: str = "", max_age: int = 0) -> str:
        """Find adoptable animals. species is cat or dog; color, gender, temperament in English; max_age in years. Leave a filter empty to skip it."""
        return out(insights.search_animals(species, color, gender, temperament, max_age))

    @tool("my_requests")
    def my_requests() -> str:
        """The signed-in user's own rescue and adoption requests."""
        return out(gather("mine", user))

    @tool("request_adoption")
    def request_adoption(animal_name: str, contact: str = "") -> str:
        """Send an adoption request. Use only when the user clearly asks to adopt one named animal. Leave contact empty to use the phone on the account; pass it only if the user gave another one."""
        return change(actions.request_adoption, animal_name, contact)

    @tool("report_animal")
    def report_animal(giving_up_own_pet: bool, species: str, location: str, details: str, color: str = "",
                      gender: str = "", age: float = 0, temperament: str = "") -> str:
        """Send a rescue report or give up a pet. Use only when the user asks for it and gave the location and a description. Ask for missing details; never invent them."""
        kind = "Give up my own pet" if giving_up_own_pet else "Rescue a sick or stray animal"
        return change(actions.report_animal, kind, species, location, details, color, gender, age or None, temperament)

    @tool("animals_in_shelter")
    def animals_in_shelter() -> str:
        """Animals in care and their condition."""
        return out(gather("rescue", user))

    @tool("doctors_and_medicines")
    def doctors_and_medicines() -> str:
        """Available doctors, medicine stock, recent records, and which animals are treated and by whom."""
        return out(gather("medical", user))

    @tool("assign_doctor")
    def assign_doctor(animal_name: str, doctor_name: str) -> str:
        """Assign a doctor to an animal. Use only when the user names both."""
        return change(actions.assign_doctor, animal_name, doctor_name)

    @tool("mark_treated")
    def mark_treated(animal_name: str) -> str:
        """Mark an animal assigned to the signed-in veterinarian as treated today. Use only when asked."""
        return change(actions.mark_treated, animal_name)

    @tool("register_animal")
    def register_animal(name: str, species: str, condition: str, status: str = "needs attention", color: str = "",
                        gender: str = "", age: float = 0, temperament: str = "", vaccinated: bool = False) -> str:
        """Register a new animal. species is cat, dog or other; status is needs attention, in care or available. The user must give the name, species and condition; ask for what is missing and never invent it."""
        return change(actions.register_animal, name, species.lower(), condition, status, color, gender, age or None, temperament, vaccinated)

    @tool("set_animal_status")
    def set_animal_status(animal_name: str, status: str) -> str:
        """Change an animal's status to needs attention, in care or available."""
        return change(actions.set_animal_status, animal_name, status.lower())

    @tool("set_animal_condition")
    def set_animal_condition(animal_name: str, condition: str) -> str:
        """Change only the animal's medical condition: healthy, injured, ill or recovering. This is not its shelter status."""
        return change(actions.set_animal_condition, animal_name, condition)

    @tool("create_rescue_request")
    def create_rescue_request(reporter: str, location: str, details: str) -> str:
        """Log a rescue request that someone phoned in. All three values must come from the user."""
        return change(actions.create_request, reporter, location, details)

    @tool("set_request_status")
    def set_request_status(request_id: int, status: str) -> str:
        """Change a rescue request's status to pending, assigned or cancelled. Find its ID first; assigned does not mean assigned to a doctor."""
        return change(actions.set_request_status, request_id, status.lower())

    @tool("find_rescue_request")
    def find_rescue_request(location: str = "", request_id: int = 0, latest: bool = False) -> str:
        """Find rescue requests by ID, location substring, or latest=True. Use the returned ID for an operation. Never use request details as an animal name."""
        return out(actions.find_rescue_requests(user, location, request_id, latest))

    @tool("assign_rescue_request_to_doctor")
    def assign_rescue_request_to_doctor(request_id: int, doctor_name: str) -> str:
        """Explain the limitation without changing data: rescue requests have no assigned-doctor field."""
        rows = actions.find_rescue_requests(user, request_id=request_id)
        if not rows:
            return f"There is no rescue request number {request_id}; nothing was changed."
        row = rows[0]
        return (f"Rescue request {request_id} at {row['location']} was not assigned to {doctor_name}. "
                "The database has no doctor-assignment field for rescue requests. Its supported status can be set to assigned.")

    @tool("accept_request")
    def accept_request(request_id: int, animal_name: str) -> str:
        """The animal of a rescue request has arrived: add it under the name the user gives. Find its ID with find_rescue_request first."""
        return change(actions.accept_request, request_id, animal_name)

    @tool("set_doctor_available")
    def set_doctor_available(doctor_name: str, available: bool) -> str:
        """Mark a doctor as available or not available."""
        return change(actions.set_doctor_available, doctor_name, available)

    @tool("add_medicine")
    def add_medicine(medicine_name: str, stock: int) -> str:
        """Add a new medicine with its stock."""
        return change(actions.add_medicine, medicine_name, stock)

    @tool("set_medicine_stock")
    def set_medicine_stock(medicine_name: str, new_stock: int) -> str:
        """Set the total stock of a medicine. To add or remove units, read the current stock first and pass the new total."""
        return change(actions.set_stock, medicine_name, new_stock)

    @tool("add_medical_record")
    def add_medical_record(animal_name: str, notes: str) -> str:
        """Save the signed-in veterinarian's own examination notes, in their words. Never write findings yourself."""
        return change(actions.add_record, animal_name, notes)

    @tool("record_prescription")
    def record_prescription(animal_name: str, medicine_name: str, quantity: int) -> str:
        """Prepare a prescription the signed-in veterinarian decided on. Never suggest a medicine or quantity. The user confirms it with a button."""
        return ask_first("prescribe", animal_name, medicine_name, quantity)

    @tool("add_adoption_request")
    def add_adoption_request(animal_name: str, adopter: str, contact: str) -> str:
        """Add an adoption request for a visitor. The user must give the adopter's name and contact."""
        return change(actions.create_adoption, animal_name, adopter, contact)

    @tool("decide_adoption")
    def decide_adoption(animal_name: str, approve: bool, adopter: str = "") -> str:
        """Prepare approving or rejecting a pending adoption request. The user confirms it with a button."""
        return ask_first("decide_adoption", animal_name, "approved" if approve else "rejected", adopter)

    @tool("decide_adoption_request")
    def decide_adoption_request(request_id: int, approve: bool) -> str:
        """Prepare approving or rejecting an adoption request by its number. The user confirms it with a button."""
        return ask_first("decide_request", request_id, "approved" if approve else "rejected")

    @tool("cancel_adoption_request")
    def cancel_adoption_request(request_id: int) -> str:
        """Cancel one pending adoption request by ID. Customers may cancel only their own request."""
        return change(actions.cancel_adoption_request, request_id)

    @tool("list_accounts")
    def list_accounts() -> str:
        """User accounts and whether they are approved."""
        return out(db.query("SELECT username, name, role, approved FROM users"))

    @tool("set_account_access")
    def set_account_access(username: str, allow: bool) -> str:
        """Prepare approving or blocking a user account. The user confirms it with a button."""
        return ask_first("set_account_access", username, allow)

    @tool("adoption_requests")
    def adoption_requests() -> str:
        """Adoption requests."""
        return out(gather("adoption", user))

    @tool("monthly_report")
    def monthly_report() -> str:
        """Animals arrived, treated and adopted per month."""
        return out(insights.monthly_report())

    @tool("run_simulation")
    def run_simulation(doctors: int = 0, staff: int = 0, capacity: int = 0, arrivals_per_day: float = 0) -> str:
        """Run a simulation. Set only requested changes; 0 keeps inputs. Results are modeled, not live animal records; staff/capacity are defaults, not database values."""
        start = insights.current_params()
        changes = {k: v for k, v in dict(doctors=doctors, staff=staff, capacity=capacity,
                                         arrivals_per_day=arrivals_per_day).items() if 0 < v <= 200}
        scenarios = [("current setup", start)] + ([("changed setup", replace(start, **changes))] if changes else [])
        if not arrivals_per_day:
            scenarios = with_busy_day(scenarios)
        results = {}
        for name, params in scenarios:
            row = dict(doctors=params.doctors, staff=params.staff, capacity=params.capacity)
            row.update(experiment(params))
            results[name] = row
        return out({"inputs_from_database": vars(start), "changes": changes,
                    "live_registered_animals": db.query(
                        "SELECT COUNT(*) n FROM animals WHERE status!='adopted'")[0]["n"],
                    "input_sources": {"doctors": "available doctor records",
                                      "arrivals_per_day": "animals registered in the last 30 days",
                                      "staff": "simulation default; not stored in the database",
                                      "capacity": "simulation default; not stored in the database"},
                    "results": results,
                    "not_modeled": ["food consumption", "medicine consumption", "budget"]})

    shelter = [animals_in_shelter, register_animal, set_animal_status]
    requests = [create_rescue_request, find_rescue_request, set_request_status, accept_request,
                assign_rescue_request_to_doctor]
    adoptions = [search_animals, adoption_requests, add_adoption_request, decide_adoption,
                 decide_adoption_request, cancel_adoption_request]
    return {"customer": {"rescue": [report_animal, my_requests],
                         "adoption": [search_animals, request_adoption, cancel_adoption_request, my_requests]},
            "vet": {"rescue": shelter,
                    "medical": [doctors_and_medicines, set_animal_condition, mark_treated, add_medical_record, record_prescription]},
            "staff": {"rescue": shelter + requests, "adoption": adoptions},
            "manager": {"rescue": shelter + requests,
                        "medical": [doctors_and_medicines, set_animal_condition, assign_doctor, set_doctor_available, add_medicine, set_medicine_stock],
                        "adoption": adoptions + [monthly_report, run_simulation],
                        "accounts": [list_accounts, set_account_access]}}[user["role"]]

def busy(error):
    return bool(re.search(r"\b(404|429|500|503|504)\b|UNAVAILABLE|RESOURCE_EXHAUSTED|NOT_FOUND|tim(e|ed) ?out",
                          f"{type(error).__name__} {error}", re.I))

def run_agent(models, changes, role, goal, description, expected, tools=()):
    """Run one agent. models loses a model that is busy, so later agents skip it.
    changes() counts database actions: after one, the agent is never run again, so nothing is done twice."""
    from crewai import Agent, Task, Crew, LLM
    before = changes()
    while True:
        llm = LLM(model=models[0], api_key=os.environ["GEMINI_API_KEY"], client_params={"http_options": {"timeout": 45_000}})
        agent = Agent(role=role, goal=goal, llm=llm, tools=list(tools), allow_delegation=False, max_iter=8, max_retry_limit=0,
                      backstory="You work at an animal rescue center. You never diagnose animals or prescribe medicine.")
        task = Task(description=description, expected_output=expected, agent=agent)
        try:
            return str(Crew(agents=[agent], tasks=[task]).kickoff())
        except Exception as e:
            if changes() != before or len(models) == 1 or not busy(e):
                raise
            models.pop(0)

def answer_ai(question, user, history, saved, waiting):
    """Manager picks specialists, they work in order, the Evaluator checks the draft against the records."""
    models, used = list(MODELS), []
    changes = lambda: len(saved) + len(waiting)
    tools = make_tools(user, used, saved, waiting)
    talk = "".join(f"User: {q}\nAssistant: {a}\n" for q, a in history[-4:])
    context = f"Earlier messages:\n{talk or 'none'}\n\nNew message from a {user['role']} "
    context += f"({'phone number already on the account' if user['phone'] else 'no phone number on the account'}): {question}"

    choices = "\n".join(f"{name}: {SPECIALISTS[name][1]}" for name in tools)
    plan = run_agent(models, changes, "Manager Agent", "Send each request to the right specialist",
                     f"{context}\n\nSpecialists:\n{choices}\n\nWhich are needed? Use as few as possible.",
                     "Only specialist names separated by commas, or none for a greeting").lower()
    routed = specialist_route(question)
    if routed:
        names = [routed] if routed in tools else []
        if routed == "adoption" and re.search(r"\b(monthly|report|simulation|simulate|compare|optimi[sz])\b", question, re.I):
            available_tools = {tool.name for tool in tools.get(routed, [])}
            if not available_tools.intersection({"monthly_report", "run_simulation"}):
                names = []
    else:
        names = [n for n in tools if n in plan]

    drafts = []
    for name in names:
        title, scope = SPECIALISTS[name]
        drafts.append(title + ": " + run_agent(
            models, changes, title, f"Handle {scope} using your tools",
            f"{context}\n\nFindings so far: {drafts or 'none'}\n\nUse your tools for every fact. "
            "Use rescue request IDs returned by find_rescue_request; never use request details as an animal name. "
            "A rescue request cannot be assigned to a doctor because the database has no doctor-assignment field; do not claim that it was. "
            "Condition and shelter status are different fields. Use an exact adoption request ID for approval or rejection. "
            "If the tools do not have the answer, say so. If you have no tool for an action, say that this account cannot do it.",
            "A short, accurate answer", tools[name]))

    can = ", ".join(sorted({t.name.replace("_", " ") for group in tools.values() for t in group}))
    records = json.dumps(used)[:20000]
    text = run_agent(models, changes, "Evaluator Agent", "Return only what the records support",
                     f"{context}\n\nDraft answers: {drafts or 'none'}\n\nActions done and saved: {saved or 'none'}\n"
                     f"Actions waiting for Confirm: {[w['text'] for w in waiting] or 'none'}\n\nDatabase records: {records}\n\n"
                     "Correct anything the records do not support, then write the final reply in the user's language. "
                     "Every action listed as saved has succeeded, so report it as done, even if the records do not show it. Never report any other action as done. "
                     "If something waits for Confirm, ask the user to press the Confirm button below. "
                     "Use one specific adoption request ID for each confirmation. Condition is not status; treatment counts come from treatment dates, not the needs-attention status. "
                     "Simulation populations are simulated, not registered animals; label model-default capacity and staff as assumptions. "
                     "Rescue request status 'assigned' is not a doctor assignment. "
                     f"This account can only do these things: {can}. If the user asked for anything else, say that their account "
                     "is not allowed to do it, and do not say that a record is missing. "
                     "Speak as one assistant and do not name the agents.", "The final reply only")
    notes = [f"Saved in the database: {m}" for m in saved]
    if names and not used:
        notes.append("The AI did not read the database for this answer. Please verify it.")
    return reply(user, [SPECIALISTS[n][0] for n in names] + ["Evaluator Agent"], text, None, notes, waiting)

def ai_problem(error):
    text = str(error)
    if isinstance(error, ImportError):
        return "CrewAI is not installed. Run: pip install -r requirements-ai.txt"
    if "429" in text or "RESOURCE_EXHAUSTED" in text:
        return "The Gemini usage limit was reached. Wait a little and try again."
    if busy(error):
        return "Gemini is busy right now. Try again in a minute."
    if "API key" in text or "API_KEY" in text or "401" in text or "403" in text:
        return "Gemini did not accept the API key. Check it and try again."
    return f"Gemini could not answer ({type(error).__name__})."

def answer(question, user, use_ai=False, history=()):
    try:
        problem = None
        if use_ai and os.getenv("GEMINI_API_KEY"):
            saved, waiting = [], []
            try:
                return answer_ai(question, user, history, saved, waiting)
            except Exception as e:      # network, quota or key errors must not stop the chat
                problem = ai_problem(e)
            if saved or waiting:        # already handled, so the offline agent must not repeat it
                return reply(user, [], "\n\n".join(saved) or "Please check this and press Confirm.", None, [problem], waiting)
        out = answer_offline(question, user, history)
        if problem:
            out["notes"].append(problem + " Showing the offline answer.")
        return out
    except (ValueError, PermissionError) as e:
        return reply(user, [], str(e))
