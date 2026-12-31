"""Agent-based model of one rescue center (Mesa). 1 step = 1 hour.
All numbers are assumptions for a classroom model, not real shelter data."""
from dataclasses import dataclass, asdict, replace
from statistics import mean
import mesa

OPEN, CLOSE = 9, 17          # working hours of staff, doctors and adopters

@dataclass(frozen=True)
class Params:
    doctors: int = 2
    staff: int = 3
    capacity: int = 60            # kennels
    arrivals_per_day: float = 8   # rescue reports
    adopters_per_day: float = 10
    transport_hours: int = 3      # report -> animal reaches the shelter
    exam_hours: int = 2
    recovery_days: float = 4
    urgent_share: float = 0.2
    days: int = 45
    warmup_days: int = 10         # ignored in results (shelter starts empty)

class Animal(mesa.Agent):
    """Travels in, waits for intake and examination, recovers, waits for a home."""
    def __init__(self, model):
        super().__init__(model)
        r = model.random
        self.species = r.choice(["cat", "dog"])
        self.urgent = r.random() < model.p.urgent_share
        self.state = "transit"
        self.timer = model.p.transport_hours
        self.arrived = None
        self.fed = True

    def step(self):
        m = self.model
        if self.state in ("transit", "recovery"):
            self.timer -= 1
            if self.timer <= 0:
                if self.state == "transit":
                    self.state, self.arrived = "intake", m.hour
                else:
                    self.state = "adoptable"

    def priority(self):               # urgent first, then longest waiting
        return (not self.urgent, self.arrived)

class Staff(mesa.Agent):
    """Each hour: register one new animal, otherwise feed up to 6."""
    def step(self):
        m = self.model
        if not m.is_open():
            return
        queue = m.in_state("intake")
        if queue:
            a = min(queue, key=Animal.priority)
            a.state = "exam_wait"
            m.events.append(("register", self.unique_id, a.unique_id))
            m.busy["staff"] += m.measuring()
            return
        hungry = [a for a in m.animals() if not a.fed and a.state != "transit"][:6]
        for a in hungry:
            a.fed = True
            m.events.append(("feed", self.unique_id, a.unique_id))
        m.busy["staff"] += bool(hungry) and m.measuring()

class Doctor(mesa.Agent):
    """Picks the highest-priority waiting animal and examines it."""
    patient, left = None, 0

    def step(self):
        m = self.model
        if not m.is_open():
            return
        if self.patient is None:
            queue = m.in_state("exam_wait")
            if not queue:
                return
            self.patient = min(queue, key=Animal.priority)
            self.patient.state, self.left = "exam", m.p.exam_hours
            m.log_wait(self.patient)
            m.live_waits.append(m.hour - self.patient.arrived)
        m.events.append(("exam", self.unique_id, self.patient.unique_id))
        self.left -= 1
        m.busy["doctor"] += m.measuring()
        if self.left <= 0:
            self.patient.state = "recovery"
            self.patient.timer = max(1, round(m.random.expovariate(1 / m.p.recovery_days) * 24))
            self.patient = None

class Adopter(mesa.Agent):
    """Visits once, wants a cat or a dog, looks at up to 5 matches."""
    def step(self):
        m = self.model
        wants = m.random.choice(["cat", "dog", "any"])
        matches = [a for a in m.in_state("adoptable") if wants in ("any", a.species)]
        for a in matches[:5]:
            if m.random.random() < 0.3:
                m.count("adopted")
                m.live["adopted"] += 1
                m.events.append(("adopt", self.unique_id, a.unique_id))
                a.remove()
                break
        m.events.append(("visit", self.unique_id, None))
        self.remove()

class Shelter(mesa.Model):
    def __init__(self, params=Params(), seed=0):
        super().__init__(rng=seed)
        self.p, self.hour = params, 0
        self.stats = dict(reports=0, turned_away=0, adopted=0, missed_meals=0)
        self.busy = dict(staff=0, doctor=0)
        # for the live view only: what happened this hour, and totals since hour 0
        self.events, self.live_waits = [], []
        self.live = dict(adopted=0, turned_away=0)
        self.waits, self.urgent_waits, self.occupancy, self.history = [], [], [], []
        Staff.create_agents(self, params.staff)
        Doctor.create_agents(self, params.doctors)

    def animals(self):
        return list(self.agents_by_type.get(Animal, []))

    def in_state(self, state):
        return [a for a in self.animals() if a.state == state]

    def is_open(self):
        return OPEN <= self.hour % 24 < CLOSE

    def measuring(self):
        return self.hour >= self.p.warmup_days * 24

    def count(self, key, n=1):
        if self.measuring():
            self.stats[key] += n

    def log_wait(self, a):
        if self.measuring():
            (self.urgent_waits if a.urgent else self.waits).append(self.hour - a.arrived)

    def step(self):
        p = self.p
        self.events = []
        # rescue reports can come at any hour; a full shelter must refuse
        if self.random.random() < p.arrivals_per_day / 24:
            self.count("reports")
            if len(self.animals()) < p.capacity:
                Animal(self)
            else:
                self.count("turned_away")
                self.live["turned_away"] += 1
        if self.is_open() and self.random.random() < p.adopters_per_day / (CLOSE - OPEN):
            Adopter(self)
        self.agents.shuffle_do("step")
        if self.hour % 24 == 23:                       # end of day
            here = [a for a in self.animals() if a.state != "transit"]
            self.count("missed_meals", sum(not a.fed for a in here))
            self.history.append(dict(day=self.hour // 24 + 1, animals=len(here),
                waiting_exam=len(self.in_state("exam_wait")),
                adoptable=len(self.in_state("adoptable"))))
            for a in here:
                a.fed = False
        if self.measuring():
            self.occupancy.append(len(self.animals()) / p.capacity)
        self.hour += 1

    def run(self):
        for _ in range(self.p.days * 24):
            self.step()
        return self

    def results(self):
        p, s = self.p, self.stats
        days = p.days - p.warmup_days
        hours = days * (CLOSE - OPEN)
        # animals still waiting at the end count too, so long queues are not hidden
        pending = [a for a in self.animals() if a.state in ("intake", "exam_wait")]
        normal = self.waits + [self.hour - a.arrived for a in pending if not a.urgent]
        urgent = self.urgent_waits + [self.hour - a.arrived for a in pending if a.urgent]
        population = [r["animals"] for r in self.history if r["day"] > p.warmup_days]
        return {
            "turned_away_pct": 100 * s["turned_away"] / max(1, s["reports"]),
            "turned_away_per_day": s["turned_away"] / max(1, days),
            "avg_wait_h": mean(normal or [0]),
            "urgent_wait_h": mean(urgent or [0]),
            "missed_meals_per_day": s["missed_meals"] / days,
            "adoptions_per_day": s["adopted"] / days,
            "expected_population": mean(population or [len(self.animals())]),
            "occupancy_pct": 100 * mean(self.occupancy),
            "doctor_load_pct": 100 * self.busy["doctor"] / max(1, p.doctors * hours),
            "staff_load_pct": 100 * self.busy["staff"] / max(1, p.staff * hours),
        }

def experiment(params=Params(), runs=10):
    """Average several random runs (same seeds for every scenario = fair comparison)."""
    out = [Shelter(params, seed).run().results() for seed in range(runs)]
    return {k: round(mean(r[k] for r in out), 2) for k in out[0]}

# Targets and daily costs are illustrative; change them to match a real center.
TARGETS = dict(turned_away_pct=5, avg_wait_h=24, urgent_wait_h=18, missed_meals_per_day=1)
COST = dict(doctors=100, staff=40, capacity=2)

def cost(p):
    return sum(getattr(p, k) * v for k, v in COST.items())

def optimize(base=Params(), runs=10):
    """Cheapest tested setup that meets every target; else the closest one."""
    rows = []
    for d in range(1, 5):
        for s in range(1, 5):
            for c in (40, 60, 80):
                p = replace(base, doctors=d, staff=s, capacity=c)
                r = experiment(p, runs)
                gap = sum(max(0, r[k] - t) / t for k, t in TARGETS.items())
                rows.append(dict(doctors=d, staff=s, capacity=c, daily_cost=cost(p),
                                 meets_targets=gap == 0, gap=round(gap, 2), **r))
    rows.sort(key=lambda r: (r["gap"], r["daily_cost"]))
    return rows
