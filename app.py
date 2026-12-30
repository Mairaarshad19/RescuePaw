import json
import os
import tomllib
from dataclasses import replace
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import actions
import auth
import db
import insights
import ui
from agents import answer
import viz
from sim import Params, Shelter, experiment, optimize, TARGETS

st.set_page_config(page_title="RescuePaw AI", page_icon=":material/pets:", layout="wide")
db.init()
SECRETS = os.path.join(ui.HERE, ".streamlit", "secrets.toml")
if not os.getenv("GEMINI_API_KEY") and os.path.exists(SECRETS):
    with open(SECRETS, "rb") as f:
        os.environ["GEMINI_API_KEY"] = tomllib.load(f).get("GEMINI_API_KEY", "")
with open(os.path.join(ui.HERE, "style.css"), encoding="utf-8") as f:
    st.html(f"<style>{f.read()}</style>")
today = lambda: str(pd.Timestamp.today().date())

def register_form(first):
    with st.form("register"):
        role = "manager" if first else st.selectbox("I am a", ["customer", "staff", "vet"], format_func=auth.ROLES.get)
        name, u = st.text_input("Full name"), st.text_input("Choose a username")
        phone = st.text_input("Phone (required for veterinarians)")
        pw = st.text_input("Password (8 or more characters)", type="password")
        if st.form_submit_button("Create account", width="stretch"):
            try:
                auth.register(u, name, pw, role, phone)
                if first:
                    st.session_state.uid = auth.login(u, pw)
                    st.rerun()
                st.success("Account created. " + ("The admin must approve it before you can sign in."
                           if role in ("staff", "vet") else "You can now sign in."))
            except ValueError as e:
                st.error(str(e))

def sign_in_form():
    with st.form("login"):
        u, pw = st.text_input("Username"), st.text_input("Password", type="password")
        if st.form_submit_button("Sign in", width="stretch"):
            try:
                st.session_state.uid = auth.login(u, pw)
                st.rerun()
            except ValueError as e:
                st.error(str(e))

user = auth.current(st.session_state.get("uid"))
if not user:
    left, right = st.columns([1.15, 1], gap="large", vertical_alignment="center")
    with left:
        ui.hero()
    with right:
        if auth.has_manager():
            sign_in, sign_up = st.tabs(["Sign in", "Register"])
            with sign_in:
                sign_in_form()
            with sign_up:
                register_form(first=False)
        else:
            st.subheader("Create the admin account")
            st.write("This is the first run. The admin approves staff and veterinarians later.")
            register_form(first=True)
    st.stop()

role = user["role"]
ICONS = {"Dashboard": "space_dashboard", "AI chatbot": "forum", "Animals": "pets", "Rescue requests": "emergency",
         "Doctors and records": "stethoscope", "Medicines": "medication", "Adoptions": "home_health",
         "ABM simulation": "monitoring", "Accounts": "group", "Report a rescue": "emergency", "Adopt a pet": "home_health"}

CAN_DO = {
    "manager": """- **Animals:** register, change status, assign a doctor
- **Rescue requests:** log, assign, cancel, accept the animal into the shelter
- **Doctors and medicines:** set availability, add a medicine, change stock
- **Adoptions:** add a request, approve or reject (asks you to confirm)
- **Accounts:** approve or block (asks you to confirm)
- **Reports:** animals per month, treatments, shelter simulation""",
    "vet": """- **Animals:** register, change status, mark your patients as treated
- **Medical records:** save your examination notes
- **Prescriptions:** record one you decided on (asks you to confirm)""",
    "staff": """- **Animals:** register, change status
- **Rescue requests:** log, assign, cancel, accept the animal into the shelter
- **Adoptions:** add a request, approve or reject (asks you to confirm)""",
    "customer": """- **Adopt:** find animals by species, color, gender, age or temperament, and ask to adopt one
- **Report:** a sick or stray animal, or give up your own pet
- **Follow up:** see the status of your requests"""}

def page_link(name):
    return st.Page(lambda: None, title=name, icon=f":material/{ICONS[name]}:",
                   url_path=name.lower().replace(" ", "-"), default=name == auth.PAGES[role][0])

# only this role's pages exist, so other URLs cannot be opened
nav = st.navigation([page_link(n) for n in auth.PAGES[role]])
page = nav.title
nav.run()
with st.sidebar:
    st.html(f'<div class="rp-user"><b>{ui.escape(user["name"])}</b><br><span>{auth.ROLES[role]}</span></div>')
    if st.button("Sign out", icon=":material/logout:"):
        st.session_state.clear()
        st.rerun()
st.logo(os.path.join(ui.HERE, "static", "wordmark.svg"), size="large", icon_image=os.path.join(ui.HERE, "static", "logo.svg"))
st.title(page)

def table(sql, args=(), empty="Nothing here yet.", hide=()):
    rows = db.query(sql, args)
    if rows:
        ui.show(rows, hide)
    else:
        st.info(empty)

def save(action, message="Saved."):
    try:
        action()
        st.session_state.flash = message
        st.rerun()
    except (ValueError, db.sqlite3.IntegrityError) as e:
        st.error(str(e))

def options(table_name, label="name"):
    return {f"{r[label]} (#{r['id']})": r["id"] for r in db.query(f"SELECT id,{label} FROM {table_name}")}

def traits():
    """Characteristic fields shared by the animal forms."""
    a, b = st.columns(2)
    return dict(species=a.selectbox("Species", ["cat", "dog", "other"]), color=b.text_input("Color (English)").strip().lower(),
                gender=a.selectbox("Gender", ["male", "female", "unknown"]),
                age=b.number_input("Age in years (approx.)", 0.0, 30.0, 1.0),
                temperament=a.selectbox("Temperament", ["calm", "playful", "shy", "friendly", "unknown"]))

def change(table_name, column, choices, label="name"):
    opts = options(table_name, label)
    if not opts:
        st.info("Nothing to update yet.")
        return
    with st.form("change_" + table_name):
        row = st.selectbox("Record", opts)
        value = st.selectbox("New " + column, choices,
                             format_func=lambda v: {1: "Available", 0: "Not available"}.get(v, v.capitalize() if isinstance(v, str) else v))
        # adoption approval changes the animal too, so ask first (error prevention)
        sure = st.checkbox("I have checked this record") if table_name == "adoptions" else True
        if st.form_submit_button("Update"):
            if sure:
                save(lambda: db.set_value(table_name, column, value, opts[row]), "Updated.")
            else:
                st.warning("Tick the box to confirm this change.")

if "flash" in st.session_state:
    st.toast(st.session_state.pop("flash"), icon=":material/check_circle:")

if page == "Dashboard":
    count = lambda where: db.query(f"SELECT COUNT(*) n FROM {where}")[0]["n"]
    ui.figures([("Need attention", count("animals WHERE status='needs attention'")),
                ("In the shelter", count("animals WHERE status!='adopted'")),
                ("For adoption", count("animals WHERE status='available'")),
                ("Pending requests", count("rescue_requests WHERE status='pending'")),
                ("Doctors available", count("doctors WHERE available=1")),
                ("Rescued in total", count("animals"))], hot="Need attention")
    left, right = st.columns([1.5, 1], gap="medium")
    report = insights.monthly_report() if role == "manager" else []
    with left:
        if report:
            st.subheader("Arrived, treated and adopted each month")
            for r in report:
                r["month"] = pd.Timestamp(r["month"] + "-01").strftime("%b %Y")
            ui.chart(ui.grouped_bars(report, "month", ["arrived", "treated", "adopted"]))
        else:
            st.subheader("Animals needing attention")
            table("SELECT name,species,color,temperament,condition,arrived FROM animals WHERE status='needs attention' ORDER BY arrived",
                  hide=("species", "color", "temperament"), empty="No animal needs attention.")
    with right:
        if role in ("manager", "vet"):
            st.subheader("Medicine stock")
            ui.stock_bars(db.query("SELECT name,stock FROM medicines ORDER BY stock"))
        else:
            st.subheader("Open rescue requests")
            table("SELECT location,status,created FROM rescue_requests WHERE status IN ('pending','assigned')", empty="No open requests.")
    if role in ("manager", "vet"):
        st.subheader("Treatment and assigned doctors")
        ui.show(insights.treatments(), hide=("species", "color", "temperament"))

elif page == "AI chatbot":
    has_key = bool(os.getenv("GEMINI_API_KEY"))
    use_ai = st.toggle("Use Gemini agents (CrewAI)", value=has_key, disabled=not has_key,
                       help="The admin adds the API key here. Offline rules are used otherwise.")
    if role == "manager":
        with st.expander("Gemini API key", icon=":material/key:"):
            with st.form("key", clear_on_submit=True, border=False):
                key = st.text_input("Key from Google AI Studio", type="password").strip()
                if st.form_submit_button("Save key") and key:
                    os.makedirs(os.path.dirname(SECRETS), exist_ok=True)
                    with open(SECRETS, "w") as f:
                        f.write(f"GEMINI_API_KEY = {json.dumps(key)}\n")
                    os.environ["GEMINI_API_KEY"] = key
                    st.session_state.flash = "Key saved on this computer."
                    st.rerun()
    log = st.session_state.setdefault(f"chat_{user['id']}", [])
    if not log and role == "customer":
        free = insights.search_animals()
        if free:
            st.subheader(f"{len(free)} animals are looking for a home")
            ui.pet_cards(free[:5], few=True)
    with st.expander("What the chatbot can do for you", icon=":material/checklist:"):
        st.markdown(CAN_DO[role])
    for turn, (asked, out) in enumerate(log):
        st.chat_message("user", avatar=":material/person:").write(asked)
        with st.chat_message("assistant", avatar=":material/pets:"):
            st.markdown(out["text"])
            rows = out["data"].get("rows") if out["data"] else None
            if rows and "vaccinated" in rows[0]:
                ui.pet_cards(rows)
            elif rows:
                ui.show(rows, hide=("species", "color", "temperament"))
            for i, item in enumerate(out["confirm"]):
                st.write(f"**{item['text']}**" + (f": {item['result']}" if "result" in item else ""))
                if "result" not in item:
                    yes, no, _ = st.columns([1, 1, 4])
                    if yes.button("Confirm", type="primary", key=f"yes{turn}_{i}"):
                        try:
                            item["result"] = actions.confirm(user, item)
                        except (ValueError, PermissionError) as e:
                            item["result"] = f"not done. {e}"
                        st.rerun()
                    if no.button("Cancel", key=f"no{turn}_{i}"):
                        item["result"] = "cancelled."
                        st.rerun()
            for note in out["notes"]:
                st.info(note)
            ui.agent_path(out["agents"])
    # tap a suggestion instead of typing it (recognition over recall)
    ideas = {"manager": ["Show animals that need medical attention", "Which animals are treated?",
                         "Show the monthly report", "Compare 1 and 3 doctors"],
             "vet": ["Show animals that need medical attention", "Show medicine stock"],
             "staff": ["Show pending rescue requests", "Which animals are ready for adoption?"],
             "customer": ["Show black cats for adoption", "Koi playful kutta available hai?", "What is the status of my requests?"]}
    pick = st.pills("Try asking", ideas[role], key=f"pick{len(log)}")
    q = st.chat_input("Ask about the shelter") or pick
    if q:
        with st.spinner("Working. Finding the best setup can take a minute."):
            log.append((q, answer(q, user, use_ai, [(asked, out["text"]) for asked, out in log])))
        st.rerun()
    if log and st.button("Clear chat"):
        log.clear()
        st.rerun()

elif page == "Animals":
    term = st.text_input("Search by name or species", icon=":material/search:")
    rows = [r for r in db.query(
        "SELECT a.name,a.species,a.color,a.temperament,a.status,a.condition,a.gender,a.age,a.vaccinated,"
        "COALESCE(d.name,'not assigned') doctor,COALESCE(a.treated_on,'not yet') treated,a.arrived "
        "FROM animals a LEFT JOIN doctors d ON d.id=a.doctor_id ORDER BY a.arrived DESC")
        if term.lower() in f"{r['name']} {r['species']}".lower()]
    for r in rows:
        r["gender"] = f"{r['gender'] or 'unknown'}, {ui.years(r.pop('age'))}"
        r["vaccinated"] = bool(r["vaccinated"])
    if rows:
        ui.show(rows, hide=("species", "color", "temperament"))
    else:
        st.info("No animal matches. Try another name or species.")
    first_tab = {"manager": ["Assign a doctor"], "vet": ["My patients"]}.get(role, [])
    *special, register, status_tab = st.tabs([*first_tab, "Register an animal", "Change status"])
    if role == "manager":
        with special[0], st.form("assign"):
            animals, doctors = options("animals"), options("doctors")
            a, d = st.selectbox("Animal", animals), st.selectbox("Doctor", doctors)
            if st.form_submit_button("Assign") and a and d:
                save(lambda: db.set_value("animals", "doctor_id", doctors[d], animals[a]), "Doctor assigned.")
    if role == "vet":
        with special[0]:
            todo = {f"{r['name']} (#{r['id']})": r["id"] for r in db.query(
                "SELECT a.id,a.name FROM animals a JOIN doctors d ON d.id=a.doctor_id "
                "WHERE d.user_id=? AND a.treated_on IS NULL", (user["id"],))}
            if todo:
                with st.form("treated"):
                    a = st.selectbox("Animal assigned to you", todo)
                    if st.form_submit_button("Mark as treated"):
                        save(lambda: db.set_value("animals", "treated_on", today(), todo[a]))
            else:
                st.info("No untreated animals are assigned to you.")
    with register, st.form("add", clear_on_submit=True):
        name = st.text_input("Name")
        details = traits()
        condition = st.text_input("Condition")
        status = st.selectbox("Status", ["needs attention", "in care", "available"], format_func=str.capitalize)
        vaccinated = int(st.checkbox("Vaccinated"))
        if st.form_submit_button("Register animal"):
            save(lambda: db.add("animals", name=name, **{**details, "color": details["color"] or "unknown"},
                                vaccinated=vaccinated, condition=condition, status=status, arrived=today()))
    with status_tab:
        change("animals", "status", ["needs attention", "in care", "available", "adopted"])

elif page == "Rescue requests":
    table("SELECT location,status,details,reporter,species animal,color,created FROM rescue_requests ORDER BY id DESC",
          empty="No rescue requests yet.")
    arrived, new, status_tab = st.tabs(["Accept into the shelter", "New request", "Change status"])
    with arrived:
        waiting = {f"{r['location']} (#{r['id']})": r for r in
                   db.query("SELECT * FROM rescue_requests WHERE status IN ('pending','assigned')")}
        if waiting:
            with st.form("accept", clear_on_submit=True):
                picked, name = st.selectbox("Request", waiting), st.text_input("Give the animal a name")
                if st.form_submit_button("Add to the shelter"):
                    save(lambda: actions.accept_request(user, waiting[picked]["id"], name), "Animal added.")
        else:
            st.info("No open requests to accept.")
    with new, st.form("add", clear_on_submit=True):
        who, where, what = st.text_input("Reported by"), st.text_input("Location"), st.text_area("What was seen?")
        if st.form_submit_button("Create request"):
            save(lambda: db.add("rescue_requests", reporter=who, location=where, details=what, status="pending", created=today()))
    with status_tab:
        change("rescue_requests", "status", ["pending", "assigned", "completed", "cancelled"], "location")

elif page == "Doctors and records":
    table("SELECT name,phone,CASE available WHEN 1 THEN 'available' ELSE 'not available' END availability FROM doctors")
    if role == "manager":
        with st.expander("Change a doctor's availability"):
            change("doctors", "available", [1, 0])
    records, prescriptions = st.tabs(["Medical records", "Prescriptions"])
    animals, meds = options("animals"), options("medicines")
    # vets sign only as themselves
    mine = db.query("SELECT id FROM doctors WHERE user_id=?", (user["id"],)) if role == "vet" else []
    with records:
        table("SELECT a.name animal,d.name doctor,m.notes,m.date FROM medical_records m JOIN animals a ON a.id=m.animal_id "
              "JOIN doctors d ON d.id=m.doctor_id ORDER BY m.id DESC", empty="No medical records yet.")
        if mine and animals:
            with st.form("rec", clear_on_submit=True):
                a, notes = st.selectbox("Animal", animals), st.text_area("Examination notes")
                if st.form_submit_button("Add record"):
                    save(lambda: db.add("medical_records", animal_id=animals[a], doctor_id=mine[0]["id"], notes=notes, date=today()))
    with prescriptions:
        table("SELECT a.name animal,m.name medicine,p.quantity,d.name doctor,p.date FROM prescriptions p "
              "JOIN animals a ON a.id=p.animal_id JOIN medicines m ON m.id=p.medicine_id JOIN doctors d ON d.id=p.doctor_id "
              "ORDER BY p.id DESC", empty="No prescriptions yet.")
        if mine and animals and meds:
            with st.form("rx", clear_on_submit=True):
                a, m = st.selectbox("Animal", animals), st.selectbox("Medicine", meds)
                n = st.number_input("Quantity", 1, 1000)
                if st.form_submit_button("Record approved prescription"):
                    save(lambda: db.prescribe(animals[a], mine[0]["id"], meds[m], n))

elif page == "Medicines":
    stock = db.query("SELECT name,stock FROM medicines ORDER BY stock")
    if stock:
        ui.stock_bars(stock)
    if role == "manager":
        update, new = st.tabs(["Update stock", "Add a medicine"])
        opts = options("medicines")
        with update, st.form("stock"):
            row, value = st.selectbox("Medicine", opts), st.number_input("New stock", 0, 100000)
            if st.form_submit_button("Update stock") and row:
                save(lambda: db.set_value("medicines", "stock", value, opts[row]), "Updated.")
        with new, st.form("add", clear_on_submit=True):
            name, amount = st.text_input("Medicine name"), st.number_input("Stock", 0, 100000)
            if st.form_submit_button("Add medicine"):
                save(lambda: db.add("medicines", name=name, stock=amount))

elif page == "Adoptions":
    table("SELECT n.name,n.species,n.color,n.temperament,a.status,a.adopter,a.contact,a.date FROM adoptions a "
          "JOIN animals n ON n.id=a.animal_id ORDER BY a.id DESC",
          hide=("species", "color", "temperament"), empty="No adoption requests yet.")
    review, new = st.tabs(["Review a request", "New request"])
    with review:
        change("adoptions", "status", ["pending", "approved", "rejected"], "adopter")
    with new:
        free = {f"{r['name']} (#{r['id']})": r["id"] for r in db.query("SELECT id,name FROM animals WHERE status='available'")}
        if free:
            with st.form("add", clear_on_submit=True):
                a = st.selectbox("Animal", free)
                who, contact = st.text_input("Adopter name"), st.text_input("Contact")
                if st.form_submit_button("Send adoption request"):
                    save(lambda: db.add("adoptions", animal_id=free[a], adopter=who, contact=contact, status="pending", date=today()))
        else:
            st.info("No animal is available right now.")

elif page == "Report a rescue":
    form, sent = st.columns([1.5, 1], gap="large")
    with form, st.form("report", clear_on_submit=True):
        kind = st.selectbox("What do you need?", ["Rescue a sick or stray animal", "Give up my own pet"])
        details = traits()
        where, what = st.text_input("Location"), st.text_area("Condition and other details")
        if st.form_submit_button("Send request"):
            save(lambda: actions.report_animal(user, kind, details["species"], where, what, details["color"],
                                               details["gender"], details["age"], details["temperament"]), "Request sent.")
    with sent:
        st.subheader("My requests")
        table("SELECT location,status,created FROM rescue_requests WHERE user_id=? ORDER BY id DESC", (user["id"],),
              empty="You have not sent a request yet.")

elif page == "Adopt a pet":
    free = insights.search_animals()
    pets, ask = st.columns([1.9, 1], gap="large")
    with pets:
        if free:
            ui.pet_cards(free)
        else:
            st.info("No pets are waiting for adoption right now.")
    with ask:
        if free:
            with st.form("adopt", clear_on_submit=True):
                st.subheader("Ask to adopt")
                names = {f"{r['name']} ({r['color']} {r['species']})": r["name"] for r in free}
                a, contact = st.selectbox("Pet", names), st.text_input("Your phone or email", value=user["phone"] or "")
                if st.form_submit_button("Send request", width="stretch"):
                    save(lambda: actions.request_adoption(user, names[a], contact), "Request sent.")
        st.subheader("My requests")
        table("SELECT n.name,n.species,n.color,n.temperament,a.status FROM adoptions a JOIN animals n ON n.id=a.animal_id "
              "WHERE a.user_id=? ORDER BY a.id DESC", (user["id"],), hide=("species", "color", "temperament"),
              empty="You have not asked to adopt yet.")

elif page == "Accounts":
    people = db.query("SELECT id,name,username,role,CASE approved WHEN 1 THEN 'active' ELSE 'waiting or blocked' END access "
                      "FROM users WHERE role!='manager'")
    if people:
        for p in people:
            p["role"] = auth.ROLES[p["role"]]
        ui.show(people, hide=("id",))
        opts = {f"{p['name']} ({p['role']}, {p['access']})": p["id"] for p in people}
        with st.form("approve"):
            who = st.selectbox("Account", opts)
            action = st.radio("Access", ["Approve", "Block"], horizontal=True)
            if st.form_submit_button("Save access"):
                save(lambda: auth.set_approved(user, opts[who], action == "Approve"))
    else:
        st.info("No one else has registered yet.")

elif page == "ABM simulation":
    st.write("Agents compete for doctors, staff and kennels. All values are assumptions, so results are not real outcomes.")
    with st.container(border=True, key="controls"):
        c1, c2, c3 = st.columns(3, gap="large")
        p = Params(doctors=c1.slider("Doctors", 1, 6, 2), staff=c1.slider("Staff", 1, 6, 3),
                   capacity=c2.slider("Kennels", 20, 120, 60, 10), arrivals_per_day=c2.slider("Rescues per day", 1, 20, 8),
                   adopters_per_day=c3.slider("Adopters per day", 1, 25, 10),
                   transport_hours=c3.slider("Transport hours", 0, 24, 3))
    one, two, three, live = st.tabs(["Run a scenario", "Compare doctors", "Find the best setup", "Live view"])
    with live:
        viz.panel(p)
    with one:
        if st.button("Run simulation", type="primary"):
            ui.figures([(ui.readable(k), v) for k, v in experiment(p).items()])
            days = Shelter(p).run().history
            lines = go.Figure([go.Scatter(name=ui.readable(k), x=[d["day"] for d in days], y=[d[k] for d in days], line_width=2.5)
                               for k in ("animals", "waiting_exam", "adoptable")])
            lines.update_layout(title="Animals in the shelter, one sample run", xaxis_title="Day")
            ui.chart(lines, 360)
    with two:
        if st.button("Compare 1 to 5 doctors", type="primary"):
            rows = [dict(doctors=d, **experiment(replace(p, doctors=d))) for d in range(1, 6)]
            for col, key in zip(st.columns(3), ("avg_wait_h", "turned_away_pct", "doctor_load_pct")):
                bars = ui.grouped_bars(rows, "doctors", [key])
                bars.update_layout(title=ui.readable(key), xaxis_title="Doctors", xaxis_dtick=1, showlegend=False)
                with col:
                    ui.chart(bars, 300)
            ui.show([{k: r[k] for k in ("doctors", "avg_wait_h", "urgent_wait_h", "turned_away_pct", "doctor_load_pct")} for r in rows])
    with three:
        st.write(f"Tests 48 setups with your demand settings. Targets: at most {TARGETS['turned_away_pct']}% turned away, "
                 f"{TARGETS['avg_wait_h']} h average wait, {TARGETS['urgent_wait_h']} h urgent wait and "
                 f"{TARGETS['missed_meals_per_day']} missed meal per day.")
        if st.button("Search for the best setup", type="primary"):
            with st.spinner("Testing 48 setups"):
                rows = optimize(p)
            best = rows[0]
            setup = f"{best['doctors']} doctors, {best['staff']} staff and {best['capacity']} kennels"
            if best["meets_targets"]:
                st.success(f"Cheapest setup that meets every target: {setup}, {best['daily_cost']} cost units per day.")
            else:
                st.warning(f"No tested setup meets every target. The closest is {setup}.")
            ui.show([{k: r[k] for k in ("doctors", "staff", "capacity", "daily_cost", "meets_targets", "turned_away_pct",
                                        "avg_wait_h", "urgent_wait_h")} for r in rows[:8]])
