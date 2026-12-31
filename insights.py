"""Database questions used by both the pages and the chatbot."""
import re
from datetime import date, timedelta
import db
from sim import Params

TRAITS = ("color", "gender", "temperament")

def search_animals(species="", color="", gender="", temperament="", max_age=0):
    """Animals available for adoption, filtered by characteristics. No private data."""
    sql = ("SELECT name,species,color,gender,age,temperament,"
           "CASE vaccinated WHEN 1 THEN 'yes' ELSE 'no' END vaccinated FROM animals WHERE status='available'")
    args = []
    for column, value in dict(species=species, color=color, gender=gender, temperament=temperament).items():
        if value:
            sql += f" AND lower({column})=lower(?)"
            args.append(value)
    if max_age:
        sql += " AND age<=?"
        args.append(max_age)
    return db.query(sql, args)

URDU = {r"billi|billiyan|cats|kitten": "cat", r"kutta|kutte|dogs|puppy": "dog", r"kali|kala|kalay": "black",
        r"safed|sufaid": "white", r"bhoori|bhura|bhoora": "brown", r"\bnar\b": "male", r"\bmada\b": "female"}

def filters_from(question):
    """Pick search filters out of an English or Roman Urdu question (offline mode)."""
    q = question.lower()
    for pattern, word in URDU.items():
        q = re.sub(pattern, word, q)
    words = set(re.findall(r"[a-z]+", q))
    found = {}
    if words & {"cat", "dog"}:
        if not {"cat", "dog"} <= words:
            found["species"] = "cat" if "cat" in words else "dog"
    for column in TRAITS:
        for row in db.query(f"SELECT DISTINCT lower({column}) v FROM animals WHERE {column}!=''"):
            if row["v"] in words:
                found[column] = row["v"]
    age = re.search(r"(?:under|below|younger than)\s*(\d+)", q)
    if age:
        found["max_age"] = int(age[1])
    return found

def monthly_report():
    """Arrivals, treatments and approved adoptions for each month."""
    return db.query("""
        SELECT month, SUM(a) arrived, SUM(t) treated, SUM(d) adopted FROM (
          SELECT substr(arrived,1,7) month, 1 a, 0 t, 0 d FROM animals
          UNION ALL SELECT substr(treated_on,1,7), 0, 1, 0 FROM animals WHERE treated_on IS NOT NULL
          UNION ALL SELECT substr(date,1,7), 0, 0, 1 FROM adoptions WHERE status='approved')
        GROUP BY month ORDER BY month""")

def current_params():
    """Use recorded arrivals and available doctors; other values are model defaults."""
    since = str(date.today() - timedelta(days=30))
    arrivals = db.query("SELECT COUNT(*) n FROM animals WHERE arrived>=?", (since,))[0]["n"]
    doctors = db.query("SELECT COUNT(*) n FROM doctors WHERE available=1")[0]["n"]
    return Params(doctors=doctors, arrivals_per_day=round(arrivals / 30, 2))

def treatments():
    """Every animal with its doctor and treatment date; untreated animals first."""
    return db.query("""
        SELECT a.name, a.species, a.color, a.temperament, a.condition, a.status, a.arrived, COALESCE(d.name,'not assigned') doctor,
               COALESCE(a.treated_on,'not yet') treated
        FROM animals a LEFT JOIN doctors d ON d.id=a.doctor_id
        ORDER BY a.treated_on IS NOT NULL, a.treated_on DESC""")

def treatment_report(month=None):
    """Count recorded treatment dates separately from animals with no treatment date."""
    rows = treatments()
    treated = [r for r in rows if r["treated"] != "not yet"
               and (month is None or r["treated"].startswith(month))]
    not_treated = [r for r in rows if r["treated"] == "not yet"]
    return {"month": month, "treated_count": len(treated), "not_treated_count": len(not_treated),
            "treated": treated, "not_treated": not_treated}
