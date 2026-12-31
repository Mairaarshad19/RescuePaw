"""Offline understanding of everyday commands (English and simple Roman Urdu).
Writes go through actions.py, which checks the role. Reads check it here."""
import re
from datetime import date
import actions
import db
import insights

URDU = {r"\bkutt[ae]\b": "dog", r"\bbilli\b": "cat", r"\b(dikhao|dikhaye|dikha do|batao)\b": "show",
        r"\b(dawai|dawa)\b": "medicine", r"\bbanao\b": "create", r"\bmanzoor\b": "approve",
        r"\b(mansookh|khatam)\b": "cancel", r"\b(shamil|darj)\b": "register", r"\bintezar\b": "waiting"}
SEE = r"\b(show|list|view|see|check|which|what|who|find|search|how much|how many|report)\b"

def need(user, *roles):
    if user["role"] not in roles:
        raise PermissionError("Your role is not allowed to do that.")

CONTACT = r"([\w.+-]+@[\w.-]+\w|\+?\d[\d -]{5,}\d)"
COLORS = {"ginger": "orange", "gray": "grey", "black": "black", "white": "white", "brown": "brown", "orange": "orange", "grey": "grey"}
ADOPTER = (r"\b(?:give|hand)\s+(?P<a>\w+)\s+to\s+(?P<p>[A-Za-z]+)",
           r"\b(?P<p>[A-Za-z]+)\s+(?:wants|would like)\s+to\s+adopt\s+(?P<a>\w+)",
           r"\badoption(?: request)?\s+(?:for|of)\s+(?P<a>\w+)\s+(?:by|for|from|to)\s+(?P<p>[A-Za-z]+)",
           r"\b(?P<a>\w+)\s+(?P<p>[A-Za-z]+)\s+ko\s+(?:adoption (?:ke|k) liye\s+)?(?:de ?do|dedo)")

def follow_up(question, history):
    """Joins a short answer to the message that was missing a detail."""
    if history:
        asked, said = history[-1]
        word = re.fullmatch(r"\s*(?:(?:the )?name is |naam |call (?:it|him|her) )?([A-Za-z]+)[.!]?\s*", question, re.I)
        contact = re.search(CONTACT, question)
        if said.startswith("What name") and word and word[1].lower() not in ("no", "cancel", "ok", "yes"):
            return f"{asked} named {word[1]}"
        if said.startswith("What is the phone") and contact:
            return f"{asked} phone {contact[0]}"
    return question

def request_reference(question):
    if re.search(r"\badopt", question, re.I):
        return None
    by_id = re.search(r"\b(?:rescue\s+)?request(?:\s+(?:id|number))?\s*#?\s*(\d+)\b", question, re.I)
    if by_id:
        return {"request_id": int(by_id[1])}
    latest = re.search(r"\b(?:latest|most recent)\s+(?:rescue\s+)?request\b", question, re.I)
    location = re.search(
        r"\b(?:rescue\s+)?requests?\s+(?:near|at|from)\s+(.+?)(?=\s+(?:to|for|by|with)\b|[,;.!?]|$)",
        question, re.I)
    if latest and location:
        return {"location": location[1].strip(), "latest": True}
    if latest:
        return {"latest": True}
    if location:
        return {"location": location[1].strip()}
    return None

def run(question, user, history=()):
    """Returns a reply, or None so the older rules can handle the message."""
    from agents import reply, named
    if user["role"] == "customer":
        return None
    question = follow_up(question, history)
    q = question.lower()
    for pattern, word in URDU.items():
        q = re.sub(pattern, word, q)
    text = question.strip().rstrip(".!")
    say = lambda message, rows=None, confirm=(): reply(user, ["Evaluator"], message, {"rows": rows} if rows else None, confirm=confirm)
    listed = lambda title, rows: say(f"{title}: {len(rows)}" if rows else f"{title}: none.", rows)
    has = lambda pattern: re.search(pattern, q)
    number = re.search(r"(?:request|#|number|no\.?)\s*#?(\d+)", q)
    number = int(number[1]) if number else None
    animal, medicine = named(question, "animals"), named(question, "medicines")

    reference = request_reference(text)
    if reference and not has(r"\b(create|add|new|log)\b"):
        rows = actions.find_rescue_requests(user, **reference)
        if not rows:
            return say("No rescue request matches that reference.")
        if len(rows) > 1 and has(r"\b(assign|cancel|accept)\b"):
            choices = ", ".join(f"#{r['id']} at {r['location']}" for r in rows)
            return say(f"Several rescue requests match. Use one ID: {choices}.")
        request = rows[0]
        doctor = named(question, "doctors")
        if has(r"\bassign\b") and (doctor or has(r"\b(?:doctor|vet|dr\.?)\b")):
            return say(f"Request #{request['id']} at {request['location']} was not assigned to a doctor. "
                       "The rescue request database has no doctor-assignment field; no data was changed.")
        if has(r"\bcancel\b"):
            return say(actions.set_request_status(user, request["id"], "cancelled"))
        if has(r"\bassign\b"):
            return say(actions.set_request_status(user, request["id"], "assigned"))
        if has(r"\baccept\b"):
            name = re.search(r"\b(?:as|named?|called)\s+([A-Za-z]+)\b", text, re.I)
            return say(actions.accept_request(user, request["id"], name[1]) if name
                       else f"Give the animal a name to accept request #{request['id']}; its description is not a name.")
        matches = "; ".join(f"#{r['id']} at {r['location']} ({r['status']})" for r in rows)
        return say("Matching rescue requests: " + matches, rows)

    detail = re.search(r"\bfor\s+(\w+)\s+(?:by|from)\s+([A-Za-z .]+?)[, ]+(?:phone|contact|number)?\s*:?\s*([\d+][\d -]{5,}|\S+@\S+)$", text, re.I)
    if detail and has(r"\badopt") and has(r"\b(create|add|new|register)\b"):
        need(user, "manager", "staff")
        pet = actions.find_animal(detail[1])
        if pet["status"] != "available":
            return say(f"{pet['name']} is not available for adoption yet. Nothing was changed.")
        done = actions.create_adoption(user, pet["name"], detail[2].strip(), detail[3])
        new = db.query("SELECT max(id) n FROM adoptions")[0]["n"]
        return say(f"{done} It is request {new}. To finish, say: approve adoption request {new}")

    if animal and has(r"\badopted\b") and has(r"\b(status|mark|change|set|update|make)\b"):
        return say(f"A status cannot be set to adopted directly; adoption needs a request. Nothing was changed. "
                   f"Say: give {animal} to (person's name) for adoption")
    doctor = named(question, "doctors")
    if doctor and animal and has(r"\bgive\b"):
        return say(actions.assign_doctor(user, animal, doctor))
    pair = next((m for m in (re.search(p, text, re.I) for p in ADOPTER) if m), None)
    if pair and not named(question, "doctors") and not has(r"\b(approve|reject)\b"):
        need(user, "manager", "staff")
        pet, person = actions.find_animal(pair["a"]), pair["p"].title()
        if pet["status"] != "available":
            return say(f"{pet['name']} is not available for adoption yet. Nothing was changed.")
        contact = re.search(CONTACT, text)
        if not contact:
            return say(f"What is the phone number or email of {person}? Reply with it and I will add the request.")
        done = actions.create_adoption(user, pet["name"], person, contact[0])
        new = db.query("SELECT max(id) n FROM adoptions")[0]["n"]
        return say(f"{done} It is request {new}. To finish, say: approve adoption request {new}")
    if has(r"\badopt"):
        verdict = has(r"\b(approve|accept|reject)")
        if verdict and number:
            item = actions.prepare(user, "decide_request", number, "rejected" if verdict[1] == "reject" else "approved")
            return say("Please check this and press Confirm.", confirm=[item])
        if has(r"\b(create|new)\b"):
            return say("Write it like this: create adoption request for Coco by Ali Khan, phone 03001234567")
        if has(SEE) and has(r"request"):
            need(user, "manager", "staff")
            return listed("Adoption requests", db.query("SELECT a.id,n.name animal,a.adopter,a.contact,a.status,a.date "
                                                        "FROM adoptions a JOIN animals n ON n.id=a.animal_id"))
    if has(r"\brequest|\brescue"):
        if number and has(r"\baccept"):
            m = re.search(r"\b(?:as|named?|called)\s+([A-Za-z]+)", text, re.I)
            return say(actions.accept_request(user, number, m[1]) if m else f"Give a name: accept request {number} as Lucky")
        if number and has(r"\bcancel"):
            return say(actions.set_request_status(user, number, "cancelled"))
        if number and has(r"\bassign"):
            return say(actions.set_request_status(user, number, "assigned"))
        if has(r"\b(create|add|new|log)\b"):
            m = re.search(r"\b(?:at|from|near)\s+(.+?)\s*(?::|,|\bfor\b)\s*(.+)$", text, re.I)
            if not m:
                other = re.search(r"(?:request|rescue)\s*(?::|for)\s*(.+?)\s+(?:at|near)\s+(.+)$", text, re.I)
                if other:
                    return say(actions.create_request(user, user["name"], other[2], other[1]))
            return say(actions.create_request(user, user["name"], m[1], m[2]) if m
                       else "Write it like this: create rescue request at Main Road: injured dog")
        if has(SEE):
            need(user, "manager", "staff")
            return listed("Rescue requests", db.query("SELECT id,reporter,location,details,status,created FROM rescue_requests ORDER BY id DESC"))
    if has(r"\b(register|add|new)\b") and has(r"\b(cat|dog)\b") and not has(r"record|medicine"):
        m = (re.search(r"\b(?:named|called|name)\s+(?:is\s+)?([A-Za-z]+)", text, re.I) or re.search(r"\b([A-Za-z]+)\s+na+m\s+k", text, re.I))
        kind = "dog" if has(r"\bdog\b") else "cat"
        color = next((v for k, v in COLORS.items() if has(rf"\b{k}\b")), "")
        if not m:
            return say(f"What name should the {color + ' ' if color else ''}{kind} have? Reply with just the name.")
        return say(actions.register_animal(user, m[1], kind, "not recorded", color=color))
    units = re.search(r"\b(\d+)\b", q)
    change = has(r"\b(add|remove|reduce|use|minus)\b")
    if change and units and (medicine or has(r"units?|medicine|stock")):
        need(user, "manager")
        amount = int(units[1]) * (1 if change[1] == "add" else -1)
        if medicine:
            stock = db.query("SELECT stock FROM medicines WHERE name=?", (medicine,))[0]["stock"]
            return say(actions.set_stock(user, medicine, stock + amount))
        m = re.search(r"(?:units? of|medicine)\s+([A-Za-z][\w -]*?)(?:\s+(?:with|stock|\d).*)?$", text, re.I)
        return say(actions.add_medicine(user, m[1], amount) if m and amount >= 0 else "I could not find that medicine.")
    if has(r"record") and has(r"\b(add|write|new)\b"):
        m = re.search(r"\bfor\s+([\w#]+)\s*[:,-]\s*(.+)$", text, re.I)
        return say(actions.add_record(user, m[1], m[2]) if m else "Write it like this: add record for Mano: wound cleaned")
    if has(r"waiting") and has(r"exam|doctor|treat"):
        need(user, "manager", "vet", "staff")
        return listed("Animals not yet examined or treated", db.query(
            "SELECT id,name,species,status FROM animals WHERE treated_on IS NULL AND status!='adopted'"))
    if has(r"treatment") and has(r"report|month"):
        need(user, "manager", "vet")
        report = insights.treatment_report(str(date.today())[:7])
        return listed("Animals treated this month (recorded treatment date)", report["treated"])
    if has(r"record|treatment|history") and has(SEE):
        need(user, "manager", "vet")
        sql = ("SELECT r.date,n.name animal,d.name doctor,r.notes FROM medical_records r JOIN animals n ON n.id=r.animal_id "
               "JOIN doctors d ON d.id=r.doctor_id" + (" WHERE n.name=?" if animal else "") + " ORDER BY r.id DESC")
        return listed("Medical records", db.query(sql, (animal,) if animal else ()))
    if has(r"stock|medicines?\b") and has(SEE) and not has(r"\d"):
        need(user, "manager", "vet")
        sql = "SELECT name,stock FROM medicines" + (" WHERE name=?" if medicine else "")
        return listed("Medicines", db.query(sql, (medicine,) if medicine else ()))
    if has(r"\b(doctors?|vets?)\b") and has(SEE) and not has(r"compare|what if|best|how many|assign|animal"):
        need(user, "manager", "vet")
        return listed("Doctors", db.query("SELECT name,phone,CASE available WHEN 1 THEN 'available' ELSE 'not available' END availability FROM doctors"))
    if has(r"unavailable|\bavailable\b") and has(r"\bdr\b|doctor") and not named(question, "doctors") and has(r"make|mark|set|karo"):
        return say("No doctor matches that name. Say 'show doctors' to see the names.")
    if has(r"\b(find|search)\b") and animal:
        need(user, "manager", "vet", "staff")
        return listed("Matching animals", db.query("SELECT id,name,species,status,condition FROM animals WHERE name=?", (animal,)))
    return None
