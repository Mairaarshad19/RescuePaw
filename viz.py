"""Live view of the Mesa model. Only reads the model; never draws random numbers."""
import os
import time
from statistics import mean
import streamlit as st
import streamlit.components.v1 as components
from ui import pet_image
from sim import Animal, Doctor, Staff, Shelter

_view = components.declare_component("shelter_live", path=os.path.join(os.path.dirname(os.path.abspath(__file__)), "live"))
SECONDS = {"1x": 2.0, "2x": 1.0, "5x": 0.4, "10x": 0.2}   # real time per simulated hour

# the same artwork as the rest of the app; coats only tell animals apart on screen
ART = {k: [pet_image(k, c, name=c) for c in ("orange", "brown", "grey", "white", "black")] for k in ("cat", "dog")}

def snapshot(m):
    animals = m.animals()
    count = {s: len(m.in_state(s)) for s in ("transit", "intake", "exam_wait", "exam", "recovery", "adoptable")}
    docs = list(m.agents_by_type.get(Doctor, []))
    hour = max(0, m.hour - 1)
    return dict(
        day=hour // 24 + 1, clock=hour % 24, open=9 <= hour % 24 < 17, count=count, events=m.events,
        animals=[dict(id=a.unique_id, state=a.state, species=a.species, urgent=a.urgent, fed=a.fed) for a in animals],
        doctors=[dict(id=d.unique_id, patient=d.patient.unique_id if d.patient else None) for d in docs],
        staff=[a.unique_id for a in m.agents_by_type.get(Staff, [])],
        kennels=len(animals), capacity=m.p.capacity,
        free_doctors=sum(d.patient is None for d in docs),
        avg_wait=round(mean(m.live_waits), 1) if m.live_waits else 0, **m.live)

def panel(params):
    s = st.session_state
    seed = st.number_input("Random seed", 0, 9999, 0)
    if s.get("live_key") != (params, seed):          # new settings start a new model
        s.live_key, s.live_model, s.live_run, s.live_last = (params, seed), Shelter(params, seed), "new", 0.0
    def press(state):
        if state == "step":
            s.live_model.step()
            state = "paused"
        elif state == "new":
            s.live_model = Shelter(params, seed)
        s.live_run = state

    over = s.live_model.hour >= params.days * 24
    for col, (label, state, off) in zip(st.columns(5), (
            ("Start", "on", s.live_run != "new"), ("Pause", "paused", s.live_run != "on"),
            ("Resume", "on", s.live_run != "paused"), ("Step 1 hour", "step", s.live_run == "on" or over),
            ("Reset", "new", False))):
        col.button(label, disabled=off, on_click=press, args=(state,))
    speed = st.radio("Speed", list(SECONDS), horizontal=True)
    every = SECONDS[speed]

    def frame():
        m = s.live_model
        if s.live_run == "on" and m.hour < params.days * 24 and time.monotonic() - s.live_last >= every * .8:
            m.step()
            s.live_last = time.monotonic()
        _view(data=snapshot(m), art=ART, ms=int(every * 800), key="shelter_view", default=None)
        if m.hour >= params.days * 24:
            st.info(f"The {params.days}-day run is complete. Press Reset to start again.")

    st.fragment(frame, run_every=every if s.live_run == "on" else None)()
