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

def run(question, user):
    """Returns a reply, or None so the older rules can handle the message."""
    from agents import reply, named
    if user["role"] == "customer":
        return None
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

    if has(r"\badopt"):
        verdict = has(r"\b(approve|accept|reject)")
        if verdict and number:
            item = actions.prepare(user, "decide_request", number, "rejected" if verdict[1] == "reject" else "approved")
            return say("Please check this and press Confirm.", confirm=[item])
        m = re.search(r"\bfor\s+(\w+)\s+(?:by|from)\s+([A-Za-z .]+?)[, ]+(?:phone|contact|number)?\s*:?\s*([\d+][\d -]{5,}|\S+@\S+)$", text, re.I)
        if m and has(r"\b(create|add|new|register)\b"):
            return say(actions.create_adoption(user, m[1], m[2].strip(), m[3]))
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
            return say(actions.create_request(user, user["name"], m[1], m[2]) if m
                       else "Write it like this: create rescue request at Main Road: injured dog")
        if has(SEE):
            need(user, "manager", "staff")
            return listed("Rescue requests", db.query("SELECT id,reporter,location,details,status,created FROM rescue_requests ORDER BY id DESC"))
    if has(r"\b(register|add|new)\b") and has(r"\b(cat|dog)\b") and not has(r"record|medicine"):
        m = (re.search(r"\b(?:named|called|name)\s+([A-Za-z]+)", text, re.I) or re.search(r"\b([A-Za-z]+)\s+na+m\s+k", text, re.I))
        return say(actions.register_animal(user, m[1], "dog" if has(r"\bdog\b") else "cat", "not recorded") if m
                   else "Give a name: register a dog named Bruno")
    units = re.search(r"\b(\d+)\b", q)
    change = has(r"\b(add|remove|reduce|use|minus)\b")
    if change and units and (medicine or has(r"units?|medicine|stock")):
        need(user, "manager")
        amount = int(units[1]) * (1 if change[1] == "add" else -1)
        if medicine:
            stock = db.query("SELECT stock FROM medicines WHERE name=?", (medicine,))[0]["stock"]
            return say(actions.set_stock(user, medicine, stock + amount))
        m = re.search(r"(?:units? of|medicine)\s+([A-Za-z][\w -]*?)(?:\s+(?:with|stock)\b.*)?$", text, re.I)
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
        rows = [r for r in insights.treatments() if r["treated"].startswith(str(date.today())[:7])]
        return listed("Animals treated this month", rows)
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
